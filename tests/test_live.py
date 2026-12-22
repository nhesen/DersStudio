"""Live GPU session protocol, local HTTP flow and failure isolation."""
from contextlib import contextmanager
import io
import json
import shutil
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
import threading
import time
import unittest
from unittest.mock import patch

from studio import jupyter, live
from tests.test_app import IsolatedClient, fixture
from tests.test_kaggle_runner import sample

TOKEN = "TEST-only..opaque_session.0000"
URL = f"https://{jupyter.HOST}/k/12345678/{TOKEN}/proxy"
FORM = dict(name="Birinci", text="Şəxsi sınaq mətni", format="wav", consent="true", speed=1.05)


class TransportTests(unittest.TestCase):
    def test_https_proxy_only(self):
        for bad in ("http://127.0.0.1", URL + "?x=y", URL + "#token", URL + "/../../data",
                    URL.replace("https:", "http:"), URL.replace("/k/", ":80/k/"),
                    URL.replace(".net", ".net.example.com"), URL.replace("/k/", "@other.invalid/k/"),
                    URL.replace(TOKEN, "...."), URL.replace(TOKEN, "%2fbad"), URL.replace("12345678", "..")):
            with self.assertRaises(jupyter.InvalidSession) as caught:
                jupyter.Session(bad)
            self.assertNotIn(TOKEN, str(caught.exception))
        self.assertNotIn(TOKEN, repr(jupyter.Session(URL + "/")))

    def test_never_follow_redirects(self):
        with patch.object(jupyter.http.client, "HTTPSConnection") as conn:
            conn.return_value.getresponse.return_value.status = 307
            with self.assertRaises(jupyter.ConnectionLost) as caught:
                jupyter.Session(URL).open()
            self.assertNotIn(TOKEN, str(caught.exception))
            self.assertEqual(conn.call_count, 1)
            self.assertEqual(conn.call_args.args[0], jupyter.HOST)

    def test_ws_fragmentation_cross_talk_and_reply_order(self):
        session = jupyter.Session(URL)
        session._kernel = "/api/kernels/K1"
        with patch.object(jupyter, "ws_connect") as start:
            socket = start.return_value.__enter__.return_value
            def send(raw):
                msg = json.loads(raw)
                self.assertFalse(msg["content"]["store_history"])
                self.assertFalse(msg["content"]["allow_stdin"])
                self.assertEqual(msg["content"]["code"], "demo")
                def packet(kind, wrong=False, **content):
                    return json.dumps(dict(msg_type=kind, content=content, parent_header=dict(
                        msg_id="not-this-job" if wrong else msg["header"]["msg_id"])))
                socket.recv.side_effect = [
                    packet("stream", wrong=True, name="stdout", text="DERS:error:install\n"),
                    packet("stream", name="stderr", text=TOKEN),
                    packet("status", wrong=True, execution_state="idle"),
                    packet("stream", name="stdout", text="DERS:start\nDERS:do"),
                    packet("execute_reply", status="ok"),
                    TimeoutError(), packet("stream", name="stdout", text="ne:192\r\n"),
                    packet("status", execution_state="idle")]
            socket.send.side_effect = send
            lines = []
            session.execute("demo", lines.append, lambda: False)
            self.assertEqual(lines, ["DERS:start", "DERS:done:192"])
            self.assertTrue(start.call_args.args[0].startswith(URL.replace("https:", "wss:") + "/api/kernels/K1/"))
            self.assertEqual(socket.send.call_count, 1)
            socket.recv.side_effect = RuntimeError(TOKEN)
            socket.send.side_effect = None
            with self.assertRaises(jupyter.ConnectionLost) as caught:
                session.execute("demo", lines.append, lambda: False)
            self.assertNotIn(TOKEN, str(caught.exception))
            self.assertEqual(socket.send.call_count, 2)

    def test_download_limits_name_truncation_and_paths(self):
        session = jupyter.Session(URL)
        name = "DersStudio_" + "a" * 32 + ".wav"
        calls = []
        @contextmanager
        def get(method, route):
            self.assertEqual(method, "GET")
            calls.append(route)
            response = io.BytesIO(b"x" * 120)
            response.status = 404 if len(calls) == 1 else 200
            yield response
        session._http = get
        folder = Path(self.enterContext(TemporaryDirectory()))
        for bad, size in (("../" + name, 120), (name, 2**32)):
            with self.assertRaises(jupyter.SessionError):
                session.download(bad, folder / "bad", size, lambda: False)
        self.assertFalse(calls)
        session.download(name, folder / "ok", 120, lambda: False)
        self.assertEqual(len(calls), 2)
        self.assertEqual((folder / "ok").stat().st_size, 120)
        for size in (119, 121):
            with self.assertRaises(jupyter.SessionError):
                session.download(name, folder / str(size), size, lambda: False)


class LiveTests(IsolatedClient):
    def setUp(self):
        super().setUp()
        self.session_type = self.enterContext(patch.object(live, "Session", autospec=True))
        self.session = self.session_type.return_value
        self.session.gpu = "Tesla T4"
        self.batch = self.enterContext(patch("studio.cloud.KaggleClient"))

    def connect_live(self):
        r = self.post("kaggle/live/connect", data={"url": URL})
        self.assertEqual(r.json(), {"connected": True, "gpu": "Tesla T4"})
        self.assertEqual(self.state()["live"], r.json())
        self.assertNotIn(TOKEN, json.dumps(self.state()))

    def job(self, **updates):
        r = self.post("kaggle/live/jobs", data=FORM | updates)
        self.assertEqual(r.status_code, 200, r.text)
        key = r.json()["id"]
        for _ in range(150):
            job = self.client.get(f"/api/jobs/{key}").json()
            if job["status"] != "running" and self.state()["active"] is None:
                data = json.dumps(job, ensure_ascii=False)
                for value in (TOKEN, FORM["text"]):
                    self.assertNotIn(value, data)
                return job
            time.sleep(.03)
        self.fail("Job did not finish")

    def test_local_guards_and_connection_error(self):
        for path in ("connect", "disconnect", "jobs"):
            self.assertEqual(self.client.post("/api/kaggle/live/" + path).status_code, 403)
        self.assertEqual(self.post("kaggle/live/jobs", data=FORM).status_code, 400)
        self.session.open.side_effect = ValueError(TOKEN)
        r = self.post("kaggle/live/connect", data={"url":URL})
        self.assertEqual(r.status_code, 400)
        self.assertNotIn(TOKEN,r.text)
        self.session.open.side_effect = None
        self.connect_live()
        self.assertEqual(self.post("kaggle/live/connect", data={"url": URL}).status_code, 409)
        for bad in ({"consent":"false"}, {"text":" "}, {"format":"mp3"}, {"speed":5}, {"lip_offset_ms":40}):
            self.assertEqual(self.post("kaggle/live/jobs", data=FORM | bad).status_code, 400)
        self.session.execute.assert_not_called()
        self.assertFalse(self.state()["jobs"])
        self.assertFalse(self.post("kaggle/live/disconnect").json()["connected"])
        self.session.close.assert_called_once()

    @unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "Requires FFmpeg")
    def test_two_renders_one_kernel_no_import_and_local_result(self):
        self.connect_live()
        source = Path(self.enterContext(TemporaryDirectory()))
        wav = sample()
        _, movie = fixture(source, "demo.mp4", "color=s=64x64:r=10:d=1",
                           "-f","lavfi","-i","sine=d=1","-c:v","mpeg4","-c:a","aac")
        for fmt, data in (("wav", wav), ("mp4", movie)):
            def run(code, on_line, stopped):
                self.assertNotIn(TOKEN, code)
                for line in ("DERS:start", TOKEN, "DERS:render", "DERS:done:" + str(len(data))):
                    on_line(line)
            def download(name, target, size, stopped):
                self.assertTrue(name.endswith("." + fmt))
                self.assertEqual(len(data), size)
                target.write_bytes(data)
            self.session.execute.side_effect = run
            self.session.download.side_effect = download
            job = self.job(format=fmt)
            self.assertEqual(job["status"], "done", job)
            self.assertEqual(job["engine"], "kaggle_live")
            self.assertEqual(self.client.get('/api/jobs/' + job["id"] + '/file').content, data)
            self.assertNotIn("remote", job)
        self.session.open.assert_called_once()
        self.assertEqual(self.session.execute.call_count, 2)
        self.batch.assert_not_called()
        self.connect()
        self.assertFalse(self.state()["live"]["connected"])
        self.assertEqual(len(self.state()["jobs"]), 2)

    def test_setup_progress_and_error_allowlist(self):
        self.connect_live()
        updates = []
        def run(code, report, stopped):
            for line in ("DERS:stage:voice_weights", "DERS:model:voice_weights:1/8",
                         "DERS:model:voice_weights:1/8:47%", "DERS:model:voice_weights:1/8:101%",
                         "DERS:stage:" + TOKEN, "DERS:model:face_weights:99/26",
                         "DERS:error:install:face_cuda:cuda"):
                report(line)
        self.session.execute.side_effect = run
        store = SimpleNamespace(live=self.session, stop=threading.Event())
        with self.assertRaisesRegex(live.LiveError, "ONNX.*GPU T4.*WAV"):
            live.render(store, {"id": "1" * 32}, dict(format="wav", text="Salam", speed=1, lip_offset_ms=0),
                        None, updates.append)
        self.assertEqual(len(updates), 3)
        self.assertIn("LocalDoc", updates[0])
        self.assertIn("1/8", updates[1])
        self.assertIn("1/8 • 47%", updates[2])
        self.session.execute.side_effect = lambda code, report, stopped: report("DERS:error:install:face_cuda:cuda304")
        self.assertRegex(self.job(format="mp4")["message"], "CUDA 304.*yeniləyib.*WAV")
        self.session.execute.side_effect = lambda code, report, stopped: report("DERS:error:install:face_cli:" + TOKEN)
        self.assertEqual(self.job()["message"], live._ERRORS["DERS:error:install"])
        self.session.download.assert_not_called()

    def test_error_does_not_resubmit_or_disclose(self):
        self.connect_live()
        self.session.execute.side_effect = lambda code, report, stopped: report("DERS:error:profile")
        self.assertIn("Add Input", self.job()["message"])
        self.session.execute.side_effect = RuntimeError(TOKEN)
        self.assertEqual(self.job()["status"], "error")
        self.session.execute.side_effect = jupyter.ConnectionLost("Bağlantı kəsildi.")
        self.assertEqual(self.job()["status"], "error")
        self.assertFalse(self.state()["live"]["connected"])
        self.assertEqual(self.session.execute.call_count, 3)
        self.session.download.assert_not_called()
        self.batch.assert_not_called()

    def test_stop_tracking_no_parallel_render(self):
        self.connect_live()
        started = threading.Event()
        def wait(code, line, stopped):
            started.set()
            for _ in range(100):
                if stopped():
                    raise jupyter.TrackingStopped()
                time.sleep(.02)
        self.session.execute.side_effect = wait
        key = self.post("kaggle/live/jobs", data=FORM).json()["id"]
        self.assertTrue(started.wait(2))
        self.assertEqual(self.post("kaggle/live/disconnect").status_code, 409)
        self.assertEqual(self.post("kaggle/live/jobs", data=FORM).status_code, 409)
        self.assertEqual(self.post(f"jobs/{key}/cancel").status_code, 200)
        for _ in range(50):
            if self.state()["active"] is None:
                break
            time.sleep(.02)
        self.assertEqual(self.state()["jobs"][0]["status"], "stopped")
        self.session.execute.assert_called_once()
        self.session.download.assert_not_called()
        self.session.close.assert_not_called()
