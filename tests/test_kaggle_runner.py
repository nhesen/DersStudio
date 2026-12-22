"""Exercise the private script without Kaggle, model downloads or a GPU."""
import contextlib
import errno
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import wave
import zipfile

from studio import kaggle_runner as runner


def sample():
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", ""))
        wav.writeframes((b"\x00\x20" * 20 + b"\x00\xe0" * 20) * 1800)
    return data.getvalue()


class KaggleRunnerTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.inputs = self.root / "input"
        self.output = self.root / "output"
        self.profile = self.root / "staged"
        self.inputs.mkdir()
        self.output.mkdir()
        self.manifest = json.dumps({"schema": 1, "transcript": "Şəxsi nümunə"})
        self.request = dict(text="Yeni mətn.\n‘'''’", format="mp4", speed=1.1, lip_offset_ms=-80)

    def unpacked(self):
        (self.inputs / runner.MANIFEST).write_text(self.manifest, encoding="utf-8")
        (self.inputs / runner.VOICE).write_bytes(sample())

    def test_private_zip_nested_case_insensitive_members_only(self):
        with zipfile.ZipFile(self.inputs / "dersstudio_profil.zip", "w") as z:
            z.writestr("profil/" + runner.MANIFEST.lower(), self.manifest)
            z.writestr("profil/" + runner.VOICE, sample())
            z.writestr("profil/" + runner.AVATAR, b"video")
            z.writestr("../outside.py", b"never extract")
        runner.stage_profile(self.inputs, self.profile, True)
        self.assertEqual({p.name for p in self.profile.iterdir()}, set(runner.LIMITS))
        self.assertFalse((self.root / "outside.py").exists())

    def test_duplicate_download_name(self):
        with zipfile.ZipFile(self.inputs / "DersStudio_Profil (1).zip", "w") as z:
            z.writestr(runner.MANIFEST, self.manifest)
            z.writestr(runner.VOICE, sample())
        runner.stage_profile(self.inputs, self.profile, False)
        self.assertTrue((self.profile / runner.VOICE).is_file())

    def test_unpacked_wav_needs_no_avatar(self):
        self.unpacked()
        runner.stage_profile(self.inputs, self.profile, False)
        self.assertEqual((self.profile / runner.VOICE).read_bytes(), sample())
        with self.assertRaises(ValueError):
            runner.stage_profile(self.inputs, self.root / "movie", True)

    def test_does_not_mix_profiles_or_accept_duplicate_entries(self):
        self.unpacked()
        other = self.inputs / "second"
        other.mkdir()
        (other / runner.AVATAR).write_bytes(b"video")
        with self.assertRaises(ValueError):
            runner.stage_profile(self.inputs, self.profile, True)
        (other / runner.MANIFEST).write_text(self.manifest)
        with self.assertRaises(ValueError):
            runner.stage_profile(self.inputs, self.root / "other", False)

    def test_invalid_transcript_truncated_audio_size_limit(self):
        self.unpacked()
        (self.inputs / runner.MANIFEST).write_text('{"schema":1,"transcript":" "}')
        with self.assertRaisesRegex(ValueError, "mətn"):
            runner.stage_profile(self.inputs, self.profile, False)
        self.unpacked()
        (self.inputs / runner.VOICE).write_bytes(sample()[:-100])
        with self.assertRaisesRegex(ValueError, "PCM"):
            runner.stage_profile(self.inputs, self.root / "truncated", False)
        with patch.dict(runner.LIMITS, {runner.VOICE: 10}), self.assertRaisesRegex(ValueError, "böyük"):
            runner.stage_profile(self.inputs, self.root / "large", False)

    def test_invalid_request_rejected_before_setup(self):
        for key, value in [("format", "../log"), ("speed", float("nan")), ("speed", True),
                           ("text", "  "), ("lip_offset_ms", 26), ("lip_offset_ms", False)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                runner.run_job({**self.request, key: value}, self.inputs, self.output)

    @patch.object(runner.subprocess, "run")
    @patch.object(runner.shutil, "which", return_value=None)
    def test_missing_gpu_stops_before_setup(self, _, run):
        with self.assertRaisesRegex(RuntimeError, "GPU"):
            runner.prepare(self.root, False)
        run.assert_not_called()

    @patch.object(runner.shutil, "which", side_effect=lambda x: x)
    @patch.object(runner.subprocess, "run")
    @patch.object(runner, "_run_installer")
    def test_isolated_pinned_setup_selects_cuda(self, install, run, _):
        def fake(args, **kwargs):
            text = runner.REVISION if "rev-parse" in args else "V libx264 ... A aac ..."
            return subprocess.CompletedProcess(args, 0, text)

        run.side_effect = fake
        for movie in (True, False):
            with patch.dict(os.environ, {"DERS_FACE_PYTHON": "wrong", "PYTHONPATH": "wrong"}):
                root, python, env = runner.prepare(self.root, movie)
            self.assertNotIn("DERS_FACE_PYTHON", env)
            self.assertNotIn("PYTHONPATH", env)
            self.assertEqual(env["HF_HUB_OFFLINE"], "1")
            self.assertEqual(python, root / ".venv/bin/python")
            self.assertEqual(install.call_args.args[0][3:], ("--full" if movie else "--voice", "--cuda", "--setup-only"))

    def test_installer_filters_subprocess_and_resets_reason_between_stages(self):
        script = """
import os, sys
assert os.environ['DERS_SETUP_EVENTS'] == '1'
print('DERS:stage:core')
print('connection refused')
print('DERS:stage:voice_weights')
print('Model 1/8 • private_file • 3.5 MB')
print('   47% ')
print('   101% ')
print('   90% • private_file')
print('DERS:stage:private-diagnostic')
print('DERS:done:500')
print('DERS:error:profile')
print('Model 99/8 • ignored')
print('DERS:stage:face_weights')
print('Model 2/26 • private_file • 1 MB')
print('private-diagnostic: No space left on device', file=sys.stderr)
sys.exit(1)
"""
        with contextlib.redirect_stdout(io.StringIO()) as log, self.assertRaises(runner.SetupError) as caught:
            runner._run_installer([sys.executable, "-u", "-c", script], self.root, dict(os.environ))
        self.assertEqual(log.getvalue().splitlines(), [
            "DERS:stage:core", "DERS:stage:voice_weights", "DERS:model:voice_weights:1/8",
            "DERS:model:voice_weights:1/8:47%",
            "DERS:stage:face_weights", "DERS:model:face_weights:2/26",
        ])
        self.assertEqual(caught.exception.stage, "face_weights")
        self.assertEqual(caught.exception.reason, "disk")
        self.assertNotIn("private", str(caught.exception))

    def test_known_setup_errors(self):
        for log, reason in [
            ("DERS_CUDA_FAILED RuntimeError", "cuda"),
            ("DERS_CUDA_FAILED CUDA driver initialization failed (304)", "cuda304"),
            ("libGL.so.1: cannot open shared object file", "missing_lib"),
            ("ERROR: No matching distribution found", "pip"),
            ("Xəta • fayl tam endirilmədi.", "network"),
            ("Unknown failure", "unknown"),
        ]:
            with self.subTest(log=log):
                self.assertEqual(runner._setup_reason(log), reason)

    def local_job(self, fmt, device):
        self.unpacked()
        (self.inputs / runner.AVATAR).write_bytes(b"video")
        root = Path(runner.__file__).resolve().parents[1]
        env = dict(os.environ, TEST_DEVICE=device, PYTHONUTF8="1")
        prefix = r"""
import os, shutil, subprocess
from studio import voice, video
def voice_mock(**kw):
    assert kw["text"].startswith("Yeni mətn.") and kw["transcript"] == "Şəxsi nümunə"
    assert kw["speed"] == 1.1 and kw["engine"] == "localdoc"
    kw["progress"](.05, "Səs modeli açılır (" + os.environ["TEST_DEVICE"] + ").")
    shutil.copyfile(kw["reference"], kw["output"])
def render_mock(**kw):
    assert kw["lip_sync"] and kw["lip_offset_ms"] == -80
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:r=10:d=3",
                    "-i", kw["audio"], "-c:v", "mpeg4", "-c:a", "aac", kw["output"]], check=True)
video.face_installed = video.face_cuda = lambda: True
video.render = render_mock
voice.synthesize = voice_mock
"""
        with patch.object(runner, "prepare", return_value=(root, sys.executable, env)), \
                patch.object(runner, "WORKER", prefix + runner.WORKER), contextlib.redirect_stdout(io.StringIO()) as log:
            runner.run_job({**self.request, "format": fmt}, self.inputs, self.output)
        self.assertNotIn("Şəxsi", log.getvalue())
        self.assertNotIn("Yeni mətn", log.getvalue())

    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = bool(shutil.which("ffmpeg"))

    def test_worker_exports_only_decodable_result(self):
        if not self.ffmpeg:
            self.skipTest("Requires FFmpeg")
        for fmt in ("wav", "mp4"):
            with self.subTest(fmt=fmt):
                self.local_job(fmt, "cuda:0")
                path = self.output / ("result." + fmt)
                self.assertEqual(list(self.output.iterdir()), [path])
                self.assertGreater(path.stat().st_size, 1024)
                path.unlink()

    def test_cpu_worker_never_exports(self):
        if not self.ffmpeg:
            self.skipTest("Requires FFmpeg")
        with self.assertRaisesRegex(RuntimeError, "Emal"):
            self.local_job("wav", "cpu")
        self.assertEqual(list(self.output.iterdir()), [])

    def test_output_copy_failure_or_race_does_not_publish_partial_bytes(self):
        self.profile.mkdir()
        (self.profile / "result.mp4").write_bytes(b"complete output")
        destination = self.output / "result.mp4"
        def incomplete(src, dst):
            dst.write(b"half")
            self.assertFalse(destination.exists())
            raise OSError("interrupted")
        def race(src, dst):
            dst.write(src.read())
            destination.write_bytes(b"existing movie")
        with patch.object(runner.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
            for copy in (incomplete, race):
                with patch.object(shutil, "copyfileobj", side_effect=copy), self.assertRaises(OSError):
                    runner.render_prepared(self.request, self.profile, (self.root, sys.executable, {}), destination)
                if copy == incomplete:
                    self.assertEqual(list(self.output.iterdir()), [])
                else:
                    self.assertEqual(list(self.output.iterdir()), [destination])
                    self.assertEqual(destination.read_bytes(), b"existing movie")

    def test_output_on_mount_without_hard_links(self):
        self.profile.mkdir()
        (self.profile / "result.mp4").write_bytes(b"full movie")
        destination = self.output / "result.mp4"
        with patch.object(runner.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
                patch.object(os, "link", side_effect=OSError(errno.EOPNOTSUPP, "unsupported")):
            runner.render_prepared(self.request, self.profile, (self.root, sys.executable, {}), destination)
            with self.assertRaises(FileExistsError):
                runner.render_prepared(self.request, self.profile, (self.root, sys.executable, {}), destination)
        self.assertEqual(list(self.output.iterdir()), [destination])
        self.assertEqual(destination.read_bytes(), b"full movie")
