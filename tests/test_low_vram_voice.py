"""Exercise the local low-memory voice mode without downloading ML dependencies."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch
import wave

from studio import voice, voice_worker


class LowMemoryVoiceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, DERS_LOW_VRAM="1", DERS_VOICE_CPU="0"))
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    @patch.object(voice, "voice_installed", return_value=True)
    def test_chunk_limit_and_content(self, _):
        text = ("Bu gün dərsimiz maraqlıdır. Məsələyə birlikdə baxaq! " * 4).strip()
        ref = self.folder / "ref.wav"
        ref.touch()

        def run(job, *_):
            self.assertEqual(" ".join(job["chunks"]), text)
            self.assertLessEqual(max(map(len, job["chunks"])), limit)
            if not low:
                self.assertEqual(job["chunks"], [text])
            with wave.open(job["output"], "wb") as wav:
                wav.setparams((1, 2, 24000, 0, "NONE", ""))
                wav.writeframes(bytes(480))

        for low, speed, limit in [(1, 1, 120), (1, 0.5, 60), (0, 1, 280)]:
            with self.subTest(low=low, speed=speed), patch.object(voice, "_run_worker", run):
                os.environ["DERS_LOW_VRAM"] = str(low)
                voice.synthesize(engine="localdoc", reference=ref, transcript="Nümunə.",
                                 text=text, speed=speed, output=self.folder / "result.wav",
                                 progress=lambda *_: None, cancelled=lambda: False)

    def test_cuda_missing_does_not_silently_switch_to_cpu(self):
        modules = {k: MagicMock() for k in ("numpy", "soundfile", "torch", "omnivoice")}
        modules["torch"].cuda.is_available.return_value = False
        with patch.dict(sys.modules, modules), patch.object(voice_worker, "_emit") as emit:
            voice_worker._synthesize(dict(engine="localdoc"))
            self.assertIn("CUDA", emit.call_args.kwargs["error"])
            modules["omnivoice"].OmniVoice.from_pretrained.assert_not_called()

    def test_placement_and_generation(self):
        for low, force_cpu, placement, dtype in [
            ("1", "0", "cpu", "float16"),  # load on host, then move only transformer
            ("1", "1", "cpu", "float32"),
            ("0", "1", "cuda:0", "float16"),  # opt-in only
        ]:
            os.environ.update(DERS_LOW_VRAM=low, DERS_VOICE_CPU=force_cpu)
            modules = {name: MagicMock() for name in ("numpy", "soundfile", "torch", "omnivoice")}
            torch = modules["torch"]
            torch.cuda.is_available.return_value = True
            omni = modules["omnivoice"].OmniVoice
            model = omni.from_pretrained.return_value.eval.return_value
            model.sampling_rate = 24000
            codec = model.audio_tokenizer
            model.to.side_effect = lambda device: self.assertIsNone(model.audio_tokenizer)
            audio = model.generate.return_value[0]
            audio.size = 50
            modules["numpy"].abs.return_value.max.return_value = 0.5
            modules["soundfile"].SoundFile.return_value.__enter__.return_value.tell.return_value = 0
            with self.subTest(low=low, force_cpu=force_cpu), patch.dict(sys.modules, modules), \
                 patch.object(voice_worker, "_prompt") as prompt, patch.object(voice_worker, "_emit") as emit:
                voice_worker._synthesize(dict(engine="localdoc", reference="ref.wav", transcript="Səs.",
                                              chunks=["Salam!"], speed=1, output="test.wav"))
                self.assertEqual(omni.from_pretrained.call_args.kwargs,
                                 dict(device_map=placement, dtype=getattr(torch, dtype), load_asr=False))
                if low == "1" and force_cpu == "0":
                    model.to.assert_called_once_with("cuda:0")
                else:
                    model.to.assert_not_called()
                self.assertIs(model.audio_tokenizer, codec)
                model.generate.assert_called_once_with(text="Salam!", language="az",
                                                       voice_clone_prompt=prompt.return_value,
                                                       speed=1, num_step=32)
                self.assertEqual(emit.call_args.kwargs["fraction"], 1)

    def test_cuda_oom_only_for_low_vram_gpu(self):
        exc = RuntimeError("CUDA out of memory. Tried to allocate 512 MiB")
        self.assertTrue(voice_worker._cuda_oom(exc))
        self.assertFalse(voice_worker._cuda_oom(MemoryError("Out of memory")))
        self.assertFalse(voice_worker._cuda_oom(RuntimeError("CUDA driver missing")))
        with patch.dict(os.environ, DERS_VOICE_CPU="1"):
            self.assertFalse(voice_worker._cuda_oom(exc))
        with patch.dict(os.environ, DERS_LOW_VRAM="0"):
            self.assertFalse(voice_worker._cuda_oom(exc))

    def test_oom_event_reaches_caller(self):
        script = self.folder / "voice_worker.py"
        script.write_text("""import json, sys
json.load(sys.stdin)
print('DERS:{"code":"cuda_oom","error":"GPU yaddaşı çatmadı."}')
""", encoding="utf-8")
        with patch.object(voice, "__file__", str(script)):
            with self.assertRaisesRegex(voice.VoiceMemoryError, "GPU yaddaşı"):
                voice._run_worker({}, lambda *_: None, lambda: False)
