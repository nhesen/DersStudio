"""Offline HTTP integration tests using synthetic media and isolated per-test storage."""
from contextlib import ExitStack
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

from fastapi.testclient import TestClient

from studio.app import create_app

URL = "http://127.0.0.1:8765"


def fixture(folder, name, source, *options):
    path = folder / name
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    source, "-threads", "1", *options, str(path)], check=True, timeout=30)
    return name, path.read_bytes()


class IsolatedClient(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())) / "private"
        self.stack = self.enterContext(ExitStack())
        self.connect()

    def connect(self):
        self.stack.close()
        self.client = self.stack.enter_context(TestClient(create_app(self.home), base_url=URL))
        self.headers = {"X-Ders-Token": self.state()["token"]}

    def state(self):
        r = self.client.get("/api/state")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def post(self, path, **kw):
        return self.client.post("/api/" + path, headers=self.headers, **kw)

    def delete(self, path):
        return self.client.delete("/api/" + path, headers=self.headers)


class AppTests(IsolatedClient):
    def test_local_only_and_token(self):
        for headers in ({"Host": "untrusted.invalid"}, {"Origin": "https://untrusted.invalid"},
                        {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(headers=headers):
                r = self.client.get("/api/state", headers=headers)
                self.assertIn(r.status_code, (400, 403))
                self.assertNotIn(self.headers["X-Ders-Token"], r.text)
        for token in ("", "not-a-token"):
            r = self.client.post("/api/jobs", headers={"X-Ders-Token": token})
            self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.delete("/api/jobs/invalid").status_code, 403)
        self.assertEqual(self.state()["jobs"], [])

    def test_upload_guard_precedes_parser(self):
        for name, value, status in (("Transfer-Encoding", "chunked", 411),
                                    ("Content-Length", str(2700 * 1024 ** 2), 413)):
            r = self.client.post("/api/jobs", headers=self.headers | {name: value})
            self.assertEqual(r.status_code, status)
        self.assertIsNone(self.state()["active"])

    def test_invalid_identifiers_and_consent(self):
        for record in ("xyz", "0" * 32, "profile.json", "a" * 33):
            self.assertEqual(self.client.get(f"/api/jobs/{record}/file").status_code, 404)
            self.assertEqual(self.delete("profiles/" + record).status_code, 404)
        for endpoint in ("jobs", "profiles"):
            r = self.post(endpoint, data={"engine": "upload", "format": "wav",
                                          "name": "A", "consent": "false"})
            self.assertIn(r.status_code, (400, 403))
        self.assertEqual(self.state()["profiles"], [])

    def test_recover_interrupted_render(self):
        key = "a" * 32
        folder = self.home / "jobs" / key
        work = folder / "work"
        work.mkdir(parents=True)
        (work / "temp").write_bytes(b"partial")
        (folder / "meta.json").write_text(json.dumps(
            {"id": key, "created": 1, "status": "running", "format": "mp4"}))
        self.connect()
        state = self.state()
        self.assertIsNone(state["active"])
        self.assertEqual(state["jobs"][0]["status"], "stopped")
        self.assertFalse(work.exists())
        self.assertNotEqual(self.client.get(f"/api/jobs/{key}/file").status_code, 200)

    def test_second_instance_cannot_recover_live_jobs(self):
        key = "3" * 32
        folder = self.home / "jobs" / key
        work = folder / "work"
        work.mkdir(parents=True)
        (folder / "meta.json").write_text(json.dumps(
            {"id": key, "created": 1, "status": "running", "format": "mp4"}))
        second = create_app(self.home)
        self.assertTrue(work.is_dir())
        with self.assertRaisesRegex(RuntimeError, "DERS_HOME"):
            with TestClient(second, base_url=URL):
                self.fail("a second renderer was admitted")
        self.assertTrue(work.is_dir())
        self.assertEqual(self.state()["jobs"][0]["status"], "running")
        self.connect()
        self.assertFalse(work.exists())

    def test_damaged_records_do_not_break_startup_or_other_records(self):
        for i, bad in enumerate(["[]", "{", "{}", '{"id":"other","created":1}']):
            folder = self.home / "jobs" / (str(i) * 32)
            folder.mkdir()
            (folder / "meta.json").write_text(bad)
        self.connect()
        self.assertEqual(self.state()["jobs"], [])
        self.assertEqual(self.client.get("/api/jobs/" + "0"*32).status_code, 409)
        self.assertTrue(folder.exists())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class RenderTests(IsolatedClient):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cls.voice = fixture(root, "voice.wav", "sine=frequency=430:duration=4")
            cls.short = fixture(root, "short.wav", "sine=frequency=300:duration=1.25")
            cls.clip = fixture(root, "presenter.mp4", "color=c=blue:size=320x180:duration=0.5",
                               "-c:v", "libx264", "-pix_fmt", "yuv420p")
            cls.slide = fixture(root, "board.png", "color=c=white:size=480x270", "-frames:v", "1")

    def add_profile(self):
        r = self.post("profiles", data={"name": "Müəllim", "consent": "true",
                                        "transcript": "Misal üçün səs."},
                      files={"video": self.clip, "reference": self.voice, "portrait": self.slide})
        self.assertTrue(r.is_success, r.text)
        return r.json()["id"]

    def start(self, fmt, files=None, **params):
        defaults = {"name": "Nümunə", "format": fmt, "engine": "upload", "consent": "true"}
        return self.post("jobs", data=defaults | params, files=files)

    def wait(self, key, expected="done"):
        deadline = time.monotonic() + 45
        seen = 0
        while time.monotonic() < deadline:
            response = self.client.get(f"/api/jobs/{key}")
            self.assertEqual(response.status_code, 200)
            job = response.json()
            self.assertGreaterEqual(job["progress"], seen)
            seen = job["progress"]
            if job["status"] != "running":
                self.assertEqual(job["status"], expected, job["message"])
                self.assertFalse((self.home / "jobs" / key / "work").exists())
                return job
            time.sleep(.05)
        self.fail("Timed out waiting for test render")

    def test_one_recording_becomes_reusable_voice_and_video(self):
        with tempfile.TemporaryDirectory() as directory:
            item = fixture(Path(directory), "lesson.mp4", "color=c=blue:size=320x180:duration=4",
                           "-f", "lavfi", "-i", "sine=frequency=330:duration=4",
                           "-c:v", "libx264", "-c:a", "aac", "-threads", "1")
        form = {"name": "Profil", "clip_audio": "true", "consent": "true",
                "transcript": "Salam, əziz tələbələr."}
        r = self.post("profiles", data=form, files={"video": item})
        self.assertTrue(r.is_success, r.text)
        profile = r.json()["id"]
        self.assertNotIn("transcript", r.json())
        self.assertAlmostEqual(r.json()["duration"], 4, delta=.1)
        self.assertEqual(self.client.get(f"/api/profiles/{profile}/meta.json").status_code, 404)
        self.assertEqual(self.client.get(f"/api/profiles/{profile}/reference").content[:4], b"RIFF")

        # Only the neural operation is stubbed. Re-open storage, read the original
        # reference and use real FFmpeg to assemble the lesson from a text request.
        self.connect()

        def synthesize(**kw):
            kw["output"].write_bytes(self.short[1])

        with patch("studio.voice.voice_installed", return_value=True), \
             patch("studio.voice.synthesize", side_effect=synthesize) as model:
            r = self.start("mp4", engine="localdoc", profile=profile, text="İkinci dərs.")
            self.assertTrue(r.is_success, r.text)
            self.wait(r.json()["id"])
            model.assert_called_once()
            kw = model.call_args.kwargs
            self.assertEqual(kw["text"], "İkinci dərs.")
            self.assertEqual(kw["transcript"], form["transcript"])
            self.assertTrue(kw["reference"].is_file())

    def test_lip_timing_requires_sync_and_frame_steps(self):
        for fmt, sync, offset in [("mp4", "false", 40), ("wav", "false", -40),
                                  ("mp4", "true", 20), ("mp4", "true", -240), ("mp4", "true", 240)]:
            with self.subTest(fmt=fmt, sync=sync, offset=offset):
                r = self.start(fmt, lip_sync=sync, lip_offset_ms=str(offset))
                self.assertEqual(r.status_code, 400)
                self.assertIn("dodaq", r.text.lower())
        self.assertEqual(self.state()["jobs"], [])

    def test_lip_timing_reaches_renderer(self):
        from studio import video

        render = video.render

        def simulate_face(**kwargs):
            render(**{**kwargs, "lip_sync": False, "lip_offset_ms": 0})

        with patch("studio.video.face_installed", return_value=True), \
                patch("studio.video.render", side_effect=simulate_face) as renderer:
            for offset in (None, -80, 120):
                data = {} if offset is None else {"lip_offset_ms": str(offset)}
                reply = self.start("mp4", {"clip": self.clip, "recording": self.short}, lip_sync="true", **data)
                self.assertTrue(reply.is_success, reply.text)
                job = self.wait(reply.json()["id"])
                self.assertEqual(job["lip_offset_ms"], offset or 0)
                self.assertTrue(renderer.call_args.kwargs["lip_sync"])
                self.assertEqual(renderer.call_args.kwargs["lip_offset_ms"], offset or 0)

    def test_profile_restart_render_and_delete(self):
        profile = self.add_profile()
        old_headers = self.headers.copy()
        self.connect()
        self.assertEqual(self.client.delete("/api/profiles/" + profile, headers=old_headers).status_code, 403)
        saved = self.state()["profiles"][0]
        self.assertEqual(saved["id"], profile)
        self.assertNotIn("transcript", saved)
        r = self.start("mp4", {"recording": self.short, "background": self.slide},
                       profile=profile, lip_sync="false")
        self.assertTrue(r.is_success, r.text)
        key = r.json()["id"]
        job = self.wait(key)
        self.assertEqual(job["progress"], 100)
        self.assertEqual(job["profile"], "Müəllim")
        self.assertAlmostEqual(job["duration"], 1.25, delta=.1)
        path = f"/api/jobs/{key}/file"
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content[4:8], b"ftyp")
        self.assertEqual(len(response.content), job["size"])
        partial = self.client.get(path, headers={"Range": "bytes=0-63"})
        self.assertEqual(partial.status_code, 206)
        self.assertEqual(partial.content, response.content[:64])
        # Removing a profile must not remove a completed lesson.
        self.assertTrue(self.delete("profiles/" + profile).is_success)
        self.assertFalse((self.home / "profiles" / profile).exists())
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertTrue(self.delete("jobs/" + key).is_success)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.state()["jobs"], [])

    def test_unsupported_inputs_leave_no_records(self):
        for sample in (self.short, ("voice.txt", self.voice[1]), ("invalid.wav", b"text")):
            with self.subTest(source=sample[0]):
                r = self.post("profiles", data={"name": "A", "consent": "true",
                                                "transcript": "Nümunə."},
                              files={"reference": sample})
                self.assertIn(r.status_code, (400, 422))
        for record in (("empty.wav", b""), ("bad.wav", b"Not audio"), self.clip):
            with self.subTest(source=record[0]):
                self.assertIn(self.start("wav", {"recording": record}).status_code, (400, 422))
        self.assertFalse(list((self.home / "profiles").iterdir()))
        self.assertFalse(list((self.home / "jobs").iterdir()))
        self.assertIsNone(self.state()["active"])

    def test_portrait_must_be_an_image_and_voice_must_exceed_one_click(self):
        data = {"name": "A", "consent": "true", "transcript": "Salam."}
        r = self.post("profiles", data=data, files={"portrait": ("photo.png", self.clip[1])})
        self.assertEqual(r.status_code, 400)
        audio = io.BytesIO()
        with wave.open(audio, "wb") as out:
            out.setparams((1, 2, 24000, 0, "NONE", ""))
            out.writeframes(b"\xff\x7f" + bytes(4 * 24000 * 2))
        r = self.post("profiles", data=data, files={"reference": ("click.wav", audio.getvalue())})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Mikrofonu", r.json()["detail"])
        self.assertFalse(self.state()["profiles"])

    def test_cover_art_is_not_a_presenter_video(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "audio.wav").write_bytes(self.voice[1])
            (base / "cover.png").write_bytes(self.slide[1])
            subprocess.run(["ffmpeg", "-v", "error", "-i", "audio.wav", "-i", "cover.png",
                            "-map", "0:a", "-map", "1:v", "-c:a", "aac", "-c:v", "copy",
                            "-disposition:v", "attached_pic", "cover.mp4"], check=True, cwd=base, timeout=30)
            item = ("cover.mp4", (base / "cover.mp4").read_bytes())
        r = self.post("profiles", data={"name": "A", "consent": "true"}, files={"video": item})
        self.assertEqual(r.status_code, 400)
        self.assertFalse(self.state()["profiles"])

    def test_missing_profile_asset_or_original_audio_fails_before_render(self):
        key = self.add_profile()
        with patch("studio.video.face_installed", return_value=True):
            r = self.start("mp4", profile=key, engine="original", swap="true")
            self.assertEqual(r.status_code, 400)
            self.assertIn("orijinal səs", r.json()["detail"])
        (self.home / "profiles" / key / "clip.mp4").unlink()
        with patch("studio.voice.voice_installed", return_value=True), patch("studio.voice.synthesize") as tts:
            r = self.start("mp4", engine="localdoc", profile=key, text="Salam.")
            self.assertEqual(r.status_code, 404)
            tts.assert_not_called()
        self.assertFalse(self.state()["jobs"])
        self.assertIsNone(self.state()["active"])

    def test_upload_audio_formats_and_filenames(self):
        for fmt in ("wav", "mp3"):
            with self.subTest(fmt=fmt):
                r = self.start(fmt, {"recording": ("../../rogue.wav", self.short[1])})
                self.assertTrue(r.is_success, r.text)
                key = r.json()["id"]
                self.wait(key)
                output = self.client.get(f"/api/jobs/{key}/file")
                self.assertEqual(output.status_code, 200)
                if fmt == "wav":
                    with wave.open(io.BytesIO(output.content)) as wav:
                        self.assertEqual(wav.getnchannels(), 1)
                        self.assertEqual(wav.getframerate(), 24000)
                else:
                    self.assertTrue(output.content.startswith((b"ID3", b"\xff")))
                self.assertFalse(list(self.home.rglob("rogue.wav")))

    def test_saved_audio_reuse_skips_tts_and_protects_source_during_render(self):
        from studio import video
        profile = self.add_profile()
        source = self.start("wav", {"recording": self.short}, profile=profile).json()["id"]
        self.assertEqual(self.wait(source)["profile_id"], profile)
        original = self.client.get(f"/api/jobs/{source}/file").content
        processing, resume = threading.Event(), threading.Event()
        render = video.render

        def pause(**kwargs):
            processing.set()
            resume.wait(5)
            render(**kwargs)

        with patch("studio.video.render", side_effect=pause), patch("studio.voice.synthesize") as tts:
            r = self.start("mp4", profile=profile, saved_audio=source)
            self.assertTrue(r.is_success, r.text)
            result = r.json()["id"]
            try:
                self.assertTrue(processing.wait(5))
                self.assertEqual(self.delete("jobs/" + source).status_code, 409)
            finally:
                resume.set()
            self.assertAlmostEqual(self.wait(result)["duration"], 1.25, delta=.1)
            tts.assert_not_called()
        self.assertEqual(original, self.client.get(f"/api/jobs/{source}/file").content)
        self.assertEqual(self.start("mp4", profile=profile, saved_audio=result).status_code, 400)
        self.assertEqual(self.start("mp4", {"recording": self.voice}, saved_audio=source).status_code, 400)
        self.assertTrue(self.delete("jobs/" + source).is_success)
        self.assertEqual(self.start("mp4", profile=profile, saved_audio=source).status_code, 404)
        self.assertEqual(self.client.get(f"/api/jobs/{result}/file").status_code, 200)

    def test_truncated_result_is_unavailable_until_restored(self):
        key = self.start("wav", {"recording": self.short}).json()["id"]
        self.wait(key)
        path = self.home / "jobs" / key / "output.wav"
        original = path.read_bytes()
        path.write_bytes(original[:12])
        self.assertEqual(self.state()["jobs"][0]["status"], "error")
        self.assertEqual(self.client.get(f"/api/jobs/{key}/file").status_code, 404)
        self.assertEqual(self.start("mp4", {"clip": self.clip}, saved_audio=key).status_code, 404)
        path.write_bytes(original)
        self.assertEqual(self.state()["jobs"][0]["status"], "done")
        self.assertEqual(self.client.get(f"/api/jobs/{key}/file").content, original)

    def test_busy_job_cancel_and_retry(self):
        started = threading.Event()

        def hold(**kw):
            started.set()
            until = time.monotonic() + 5
            while not kw["cancelled"]() and time.monotonic() < until:
                time.sleep(.01)
            raise RuntimeError("stopped")

        with patch("studio.external.synthesize", side_effect=hold):
            r = self.start("wav", engine="voicestudio", vs_id="abc", text="Salam.")
            self.assertTrue(r.is_success, r.text)
            key = r.json()["id"]
            self.assertTrue(started.wait(2))
            self.assertEqual(self.start("wav", {"recording": self.short}).status_code, 409)
            self.assertEqual(self.delete("jobs/" + key).status_code, 409)
            self.assertTrue(self.post(f"jobs/{key}/cancel").is_success)
            self.wait(key, "stopped")
            self.assertNotEqual(self.client.get(f"/api/jobs/{key}/file").status_code, 200)
        retry = self.start("wav", {"recording": self.short})
        self.assertTrue(retry.is_success, retry.text)
        self.wait(retry.json()["id"])

    def test_model_failure_is_explicit(self):
        with patch("studio.external.synthesize", side_effect=RuntimeError("Səs alınmadı.")):
            r = self.start("wav", engine="voicestudio", vs_id="abc", text="Salam.")
            key = r.json()["id"]
            job = self.wait(key, "error")
            self.assertIn("Səs alınmadı.", job["message"])
            self.assertNotEqual(self.client.get(f"/api/jobs/{key}/file").status_code, 200)

    def test_missing_model_never_falls_back_to_unmodified_video(self):
        with patch("studio.video.face_installed", return_value=False):
            r = self.start("mp4", {"clip": self.clip, "recording": self.short}, lip_sync="true")
        self.assertEqual(r.status_code, 400)
        self.assertIn("FaceFusion", r.text)
        self.assertFalse(self.state()["jobs"])


if __name__ == "__main__":
    unittest.main()
