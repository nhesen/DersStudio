"""Private Kaggle flow through HTTP. Only the remote transport is replaced."""
import ast
import io
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from studio import cloud, kaggle_runner, media
from tests.test_app import IsolatedClient, fixture


LESSON = {
    "name": "Local title XYZ",
    "dataset": "https://www.kaggle.com/datasets/teacher/private-profile/",
    "text": "Salam, tələbələr! ');\nprint('only literal') #",
    "consent": "true",
}


class CloudClient(IsolatedClient):
    def setUp(self):
        self.remote = self.enterContext(patch.object(cloud, "KaggleClient", autospec=True)).return_value
        self.remote.submit.side_effect = lambda dataset, slug, script: f"teacher/{slug}/1"
        self.remote.status.return_value = "complete"
        self.enterContext(patch.object(cloud, "POLL_SECONDS", .01))
        super().setUp()


class CloudAccessTests(CloudClient):
    def test_token_and_account(self):
        for path in ("kaggle/account", "kaggle/jobs", "kaggle/jobs/x/resume", "profiles/x/pack"):
            self.assertEqual(self.client.post("/api/" + path).status_code, 403)
        self.remote.account.assert_not_called()
        self.remote.account.return_value = {"username": "teacher", "remaining_hours": 2.5}
        self.assertEqual(self.post("kaggle/account").json(), self.remote.account.return_value)
        self.remote.account.side_effect = RuntimeError("secret-placeholder")
        failed = self.post("kaggle/account")
        self.assertEqual(failed.status_code, 503)
        self.assertNotIn("secret-placeholder", failed.text)

    def test_validation_precedes_submission(self):
        for params in ({"consent": "false"}, {"text": "  "}, {"text": "a" * 30001},
                       {"format": "mp3"}, {"speed": "nan"}, {"speed": "1.26"},
                       {"lip_offset_ms": 41}, {"lip_offset_ms": 240}, {"lip_offset_ms": -240},
                       {"format": "wav", "lip_offset_ms": 40},
                       {"dataset": "https://kaggle.com/code/teacher/lesson"},
                       {"dataset": "https://evil.test/datasets/teacher/data"},
                       {"dataset": "teacher/data?key=secret"}, {"dataset": "teacher/../data"}):
            with self.subTest(fields=list(params)):
                r = self.post("kaggle/jobs", data=LESSON | params)
                self.assertIn(r.status_code, (400, 422), r.text)
        with patch.object(cloud.video, "ffmpeg_ready", return_value=False):
            self.assertEqual(self.post("kaggle/jobs", data=LESSON).status_code, 400)
        self.assertFalse(self.state()["jobs"])
        self.remote.submit.assert_not_called()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class CloudRenderTests(CloudClient):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tone = "sine=frequency=420:duration=4"
            cls.wav = fixture(root, "voice.wav", tone)
            cls.mp4 = fixture(root, "camera.mp4", "color=c=blue:size=160x90:duration=4",
                              "-f", "lavfi", "-i", tone, "-c:v", "libx264", "-c:a", "aac")

    def download(self, ref, path):
        path.write_bytes(self.mp4[1] if path.suffix == ".mp4" else self.wav[1])

    def start(self, **options):
        r = self.post("kaggle/jobs", data=LESSON | options)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["id"]

    def wait(self, key, status="done"):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            job = self.client.get(f"/api/jobs/{key}").json()
            if job["status"] != "running":
                self.assertEqual(job["status"], status, job["message"])
                self.assertFalse((self.home / "jobs" / key / "work").exists())
                self.assertIsNone(self.state()["active"])
                return job
            time.sleep(.01)
        self.fail("Kaggle monitor did not finish")

    def test_video_queue_download_and_private_request(self):
        self.remote.download.side_effect = self.download
        self.remote.status.side_effect = ["queued", cloud.KaggleError("offline"), "running", "complete"]
        key = self.start(format="mp4", lip_offset_ms=-40, speed="1.15")
        job = self.wait(key)
        ref = f"teacher/dersstudio-{key}/1"
        self.assertEqual(job["remote"], ref)
        self.assertEqual(job["progress"], 100)
        self.assertAlmostEqual(job["duration"], 4, delta=.1)
        self.assertTrue(job["lip_sync"])
        self.remote.submit.assert_called_once()
        dataset, slug, script = self.remote.submit.call_args.args
        self.assertEqual((dataset, slug), ("teacher/private-profile", "dersstudio-" + key))
        requests = [n.value for n in ast.parse(script).body if isinstance(n, ast.Assign)
                    and getattr(n.targets[0], "id", None) == "REQUEST"]
        self.assertEqual(len(requests), 1)
        self.assertEqual(ast.literal_eval(requests[0]), {
            "text": LESSON["text"], "format": "mp4", "lip_offset_ms": -40, "speed": 1.15})
        for local in (dataset, LESSON["name"], self.headers["X-Ders-Token"], str(self.home)):
            self.assertNotIn(local, script)
        meta = (self.home / "jobs" / key / "meta.json").read_text(encoding="utf-8")
        for private in (LESSON["text"], dataset, self.headers["X-Ders-Token"]):
            self.assertNotIn(private, json.loads(meta).values())
            self.assertNotIn(private, job.values())
        self.assertEqual([c.args for c in self.remote.status.call_args_list], [(ref,)] * 4)
        r = self.client.get(f"/api/jobs/{key}/file?download=true")
        self.assertEqual(r.content, self.mp4[1])
        self.assertIn("attachment", r.headers["content-disposition"])
        self.assertEqual(self.post(f"kaggle/jobs/{key}/resume").status_code, 400)

    def test_stop_monitor_restart_and_resume_without_new_submission(self):
        polled = threading.Event()

        def running(ref):
            polled.set()
            return "running"

        self.remote.status.side_effect = running
        key = self.start(format="wav", dataset="teacher/private-profile")
        self.assertTrue(polled.wait(5))
        self.assertEqual(self.post("kaggle/jobs", data=LESSON).status_code, 409)
        self.assertEqual(self.delete("jobs/" + key).status_code, 409)
        self.assertEqual(self.post(f"kaggle/jobs/{key}/resume").status_code, 409)
        self.assertEqual(self.post(f"jobs/{key}/cancel").status_code, 200)
        paused = self.wait(key, "stopped")
        self.assertIn("Kaggle", paused["message"])
        self.remote.download.assert_not_called()
        self.connect()
        self.remote.status.side_effect = None
        self.remote.download.side_effect = self.download
        self.assertEqual(self.post(f"kaggle/jobs/{key}/resume").json()["id"], key)
        job = self.wait(key)
        self.assertEqual(job["remote"], paused["remote"])
        self.assertFalse(job["lip_sync"])
        self.remote.submit.assert_called_once()
        self.assertEqual(self.client.get(f"/api/jobs/{key}/file").content, self.wav[1])

    def test_restart_recovers_interrupted_download_from_exact_revision(self):
        key = "d" * 32
        ref = f"teacher/dersstudio-{key}/1"
        folder = self.home / "jobs" / key
        work = folder / "work"
        work.mkdir(parents=True)
        (work / "output.wav").write_bytes(b"partial")
        (folder / "meta.json").write_text(json.dumps({
            "id": key, "created": 123, "engine": "kaggle", "status": "running",
            "format": "wav", "remote": ref, "progress": 0,
        }), encoding="utf-8")
        self.connect()
        job = self.wait(key, "stopped")
        self.assertEqual(job["remote"], ref)
        self.assertEqual(self.client.get(f"/api/jobs/{key}/file").status_code, 404)
        self.remote.download.side_effect = self.download
        self.assertEqual(self.post(f"kaggle/jobs/{key}/resume").status_code, 200)
        self.wait(key)
        self.remote.status.assert_called_once_with(ref)
        self.remote.submit.assert_not_called()

    def test_stop_during_submission_keeps_remote_reference(self):
        sending = threading.Event()
        acknowledge = threading.Event()

        def submit(dataset, slug, script):
            sending.set()
            acknowledge.wait(10)
            return f"teacher/{slug}/1"

        self.remote.submit.side_effect = submit
        key = self.start()
        try:
            self.assertTrue(sending.wait(5))
            self.assertEqual(self.post(f"jobs/{key}/cancel").status_code, 200)
        finally:
            acknowledge.set()
        job = self.wait(key, "stopped")
        self.assertEqual(job["remote"], f"teacher/dersstudio-{key}/1")
        self.remote.submit.assert_called_once()
        self.remote.status.assert_not_called()
        self.remote.download.assert_not_called()

    def test_lost_connection_and_failed_download_can_resume(self):
        self.remote.status.side_effect = cloud.KaggleError("offline")
        key = self.start(format="wav")
        self.wait(key, "error")
        self.assertEqual(self.remote.status.call_count, 5)
        self.remote.status.side_effect = None
        self.remote.download.side_effect = RuntimeError("private signed URL")
        self.post(f"kaggle/jobs/{key}/resume")
        self.assertNotIn("signed URL", self.wait(key, "error")["message"])
        self.assertEqual(self.client.get(f"/api/jobs/{key}/file").status_code, 404)
        self.remote.download.side_effect = self.download
        self.post(f"kaggle/jobs/{key}/resume")
        self.wait(key)
        self.remote.submit.assert_called_once()

    def test_submission_failure_never_retried(self):
        self.remote.submit.side_effect = RuntimeError("signed URL")
        key = self.start()
        job = self.wait(key, "error")
        self.assertNotIn("signed URL", job["message"])
        self.assertNotIn("remote", job)
        self.assertEqual(self.post(f"kaggle/jobs/{key}/resume").status_code, 400)
        self.remote.submit.assert_called_once()
        self.remote.status.assert_not_called()

    def test_invalid_or_incomplete_video_is_not_published(self):
        for content in (b"broken", self.wav[1]):
            self.remote.download.side_effect = lambda ref, path: path.write_bytes(content)
            key = self.start()
            self.wait(key, "error")
            self.assertEqual(self.client.get(f"/api/jobs/{key}/file").status_code, 404)
            self.assertFalse((self.home / "jobs" / key / "output.mp4").exists())

    def test_camera_and_audio_only_profiles_match_runner_schema(self):
        for camera in (False, True):
            data = {"name": "Local Teacher", "transcript": "İcazəli sınaq.", "consent": "true"}
            if camera:
                data["clip_audio"] = "true"
            files = {"video": self.mp4} if camera else {"reference": self.wav}
            profile = self.post("profiles", data=data, files=files)
            self.assertEqual(profile.status_code, 200, profile.text)
            self.assertNotIn("transcript", profile.json())
            r = self.post(f"profiles/{profile.json()['id']}/pack")
            self.assertEqual(r.status_code, 200)
            self.assertIn("DersStudio_Profil.zip", r.headers["content-disposition"])
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                names = {"DersStudio_Ses.wav", "DersStudio_Profil.json"}
                if camera:
                    names.add("DersStudio_Avatar.mp4")
                self.assertEqual(set(z.namelist()), names)
                self.assertEqual(json.loads(z.read("DersStudio_Profil.json")),
                                 {"schema": 1, "transcript": data["transcript"]})
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "DersStudio_Profil.zip").write_bytes(r.content)
                staged = root / "staged"
                kaggle_runner.stage_profile(root, staged, video=camera)
                self.assertEqual(media.probe(staged / "DersStudio_Ses.wav")[0], {"audio"})
                if camera:
                    self.assertEqual(media.probe(staged / "DersStudio_Avatar.mp4")[0], {"video"})
        self.remote.submit.assert_not_called()
