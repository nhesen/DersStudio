"""Offline integration tests for the separate RTX test and local Studio."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import rtx_test as rtx
from studio import media, storage, voice
from tests.test_video import _ffmpeg


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Dərs [test]"
        self.root.mkdir()
        self.enterContext(patch.object(rtx, "ROOT", self.root))
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root), DERS_FACE_DIR="old",
                                     DERS_HOME="old", DERS_VOICE_CPU="1"))
        self.enterContext(redirect_stdout(io.StringIO()))
        rtx.configure()

    def test_cancelled_menu_leaves_media_unread(self):
        (self.root / rtx.ARCHIVE).touch()
        with patch.object(sys, "prefix", str(self.root / ".venv")), patch("builtins.input", return_value=""), \
             patch.object(rtx, "check_gpu") as gpu, patch.object(rtx, "unpack") as unpack:
            rtx.main()
        gpu.assert_not_called()
        unpack.assert_not_called()
        self.assertNotIn("DERS_FACE_DIR", os.environ)
        self.assertNotIn("DERS_VOICE_CPU", os.environ)
        self.assertEqual(storage.home(), self.root.resolve() / "DersStudio-RTX")
        self.assertFalse(storage.home().exists())

    def test_explicit_oom_retry_uses_cpu_only_for_speech(self):
        def synth(**kw):
            if os.environ.get("DERS_VOICE_CPU") != "1":
                raise voice.VoiceMemoryError()
            kw["progress"](.05, "Səs modeli açılır (cpu).")
        with patch.object(voice, "synthesize", side_effect=synth) as run:
            with patch("builtins.input", return_value=""), self.assertRaises(voice.VoiceMemoryError):
                rtx.speak(self.root, "Ref.", "Test.", self.root / "out.wav")
            self.assertEqual(run.call_count, 1)
            with patch("builtins.input", return_value="1"):
                self.assertEqual(rtx.speak(self.root, "Ref.", "Test.", self.root / "out.wav"), "CPU")
            self.assertEqual(run.call_count, 3)
            self.assertNotIn("DERS_VOICE_CPU", os.environ)

    def test_silent_cpu_fallback_is_not_reported_as_cuda(self):
        for msg in (None, "Model (cpu)."):
            def synth(**kw):
                if msg:
                    kw["progress"](.05, msg)
            with patch.object(voice, "synthesize", side_effect=synth), self.assertRaisesRegex(RuntimeError, "cihaz"):
                rtx.speak(self.root, "Ref.", "Test.", self.root / "out.wav")

    def test_existing_cuda_modules_are_rechecked_without_pip(self):
        with patch.object(rtx.setup, "TOOLS", self.root), patch.object(rtx.setup, "run") as run, \
             patch.object(rtx.importlib.metadata, "version", return_value="2.8.0+cu128"), \
             patch.object(rtx.voice, "voice_installed", return_value=True), \
             patch.object(rtx.voice, "localdoc_incomplete", return_value=False), \
             patch.object(rtx.video, "face_installed", return_value=True), \
             patch.object(rtx.video, "face_cuda", return_value=True), patch.object(rtx.setup, "install") as install:
            (self.root / "localdoc").mkdir()
            (self.root / "localdoc" / ".complete").touch()
            rtx.prepare_voice()
            rtx.prepare_face()
            install.assert_not_called()
            self.assertIn("cuda:0", run.call_args_list[0].args[-1])
            self.assertEqual(run.call_args_list[-1].args[-1], "--check-cuda")

    def test_cpu_voice_install_is_upgraded_without_redownloading_weights(self):
        (self.root / "localdoc").mkdir()
        (self.root / "localdoc" / ".complete").touch()
        with patch.object(rtx.setup, "TOOLS", self.root), patch.object(rtx.setup, "run"), \
             patch.object(rtx.importlib.metadata, "version", return_value="2.8.0+cpu"), \
             patch.object(rtx.voice, "voice_installed", return_value=True), \
             patch.object(rtx.voice, "localdoc_incomplete", return_value=False), \
             patch.object(rtx.setup, "voice") as install, patch.object(rtx.setup, "prepare") as weights:
            rtx.prepare_voice()
            install.assert_called_once_with(Path(sys.executable), cuda=True)
            weights.assert_not_called()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg")
    def test_archive_both_modes_wav_survives_broken_video(self):
        import zipfile
        audio, clip = self.root / "test.wav", self.root / "test.mp4"
        _ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=4", audio)
        _ffmpeg("-f", "lavfi", "-i", "color=blue:size=320x180:duration=4", "-c:v", "libx264", clip)
        with zipfile.ZipFile(self.root / rtx.ARCHIVE, "w") as z:
            z.writestr(rtx.MANIFEST, '{"schema":1,"transcript":"Nümunə."}')
            z.write(audio, rtx.VOICE)
            z.write(clip, rtx.AVATAR)
        self.enterContext(patch.object(sys, "prefix", str(self.root / ".venv")))
        self.enterContext(patch.object(rtx, "check_gpu"))
        self.enterContext(patch.object(rtx, "prepare_voice"))
        self.enterContext(patch.object(rtx, "prepare_face"))
        self.enterContext(patch.object(os, "startfile", create=True))
        shell = self.enterContext(patch.object(rtx.setup, "run"))
        with patch("builtins.input", return_value="2"):
            rtx.main()
            rtx.main()
        self.assertEqual(shell.call_args.args[1:], ("run.py", "--port", "8766", "--local-studio"))
        store = storage.Store(storage.home())
        p, = storage.records(store.profiles)
        self.assertEqual(p["transcript"], "Nümunə.")
        for asset in ("reference", "video"):
            self.assertTrue(storage.asset_path(store.profiles / p["id"], p, asset).is_file())

        def synth(**kw):
            self.assertEqual(kw["text"], rtx.SAMPLE)
            kw["progress"](.05, "Model (cuda:0, səs kodeki CPU-da).")
            shutil.copyfile(kw["reference"], kw["output"])

        def render(**kw):
            self.assertTrue(kw["lip_sync"])
            _ffmpeg("-i", kw["video"], "-i", kw["audio"], "-c:v", "copy", "-c:a", "aac", kw["output"])

        with patch("builtins.input", return_value="1"), patch.object(voice, "synthesize", side_effect=synth):
            with patch.object(rtx.video, "render", side_effect=lambda **kw: shutil.copyfile(clip, kw["output"])), \
                 self.assertRaises(RuntimeError):
                rtx.main()
            first, = (self.root / "Netice").iterdir()
            self.assertTrue((first / "Ses.wav").is_file())
            self.assertFalse((first / "Ders.mp4").exists())
            with patch.object(rtx.video, "render", side_effect=render):
                rtx.main()
        output, = (self.root / "Netice").glob("*/Ders.mp4")
        self.assertEqual(media.probe(output)[0], {"video", "audio"})
        self.assertNotEqual(first, output.parent)
        report = (output.parent / "Vaxt.txt").read_text(encoding="utf-8-sig")
        self.assertIn("CUDA", report)
        self.assertNotIn("Nümunə", report)
