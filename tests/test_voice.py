"""Run with Python's unittest. No network, ML runtime, or speaker recording needed."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from studio import voice


class TextTests(unittest.TestCase):
    def test_azerbaijani_numbers(self):
        for raw, expected in [
            ("0", "sıfır"), ("100", "yüz"), ("1000", "min"),
            ("2026-cı il", "iki min iyirmi altıncı il"),
            ("1-ci, 2-ci, 3-cü", "birinci, ikinci, üçüncü"),
            ("1.05", "bir tam yüzdə beş"), ("-3,7", "mənfi üç tam onda yeddi"),
            ("−0,05°C!", "mənfi sıfır tam yüzdə beş dərəcə Selsi!"),
            ("10-dan 13-ə", "ondan on üçə"),
            ("2 kq, 15sm, 70 ₼.", "iki kiloqram, on beş santimetr, yetmiş manat."),
            ("5 kq-lıq", "beş kiloqramlıq"),
            ("20 m/s, 72 km/saat", "saniyədə iyirmi metr, saatda yetmiş iki kilometr"),
            ("5 m², 10 metr, 7 km/s", "beş m², on metr, yeddi km/s"),
            ("90%-dən 95%-ə", "doxsan faizdən doxsan beş faizə"),
            ("90%-i", "doxsan faizi"), ("75 %", "yetmiş beş faiz"),
            ("012", "sıfır bir iki"), ("1050012", "bir milyon əlli min on iki"),
            ("Bu sualı həll edin.", "Bu sualı həll edin."),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(voice.normalize_text(raw), expected)

    def test_long_text(self):
        paragraph = "Bu gün dərsimiz maraqlıdır. Məsələyə birlikdə baxaq!"
        text = "\n".join((paragraph, paragraph * 9, "a" * 800))
        parts = voice.split_text(text, 52)
        self.assertTrue(all(0 < len(part) <= 52 for part in parts))
        self.assertEqual(parts[0], paragraph)
        self.assertEqual("".join("".join(parts).split()), "".join(text.split()))
        self.assertEqual(voice.split_text("  \n\t"), [])
        with self.assertRaises(ValueError):
            voice.split_text(text, 0)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.ref = self.folder / "ref.wav"
        self.ref.touch()
        self.out = self.folder / "result.wav"
        self.args = dict(engine="localdoc", reference=self.ref, transcript="Nümunə.",
                         text="25 sual.", speed=1, output=self.out,
                         progress=lambda *_: None, cancelled=lambda: False)

    def test_preflight(self):
        for bad in (dict(engine="invalid"), dict(speed=float("nan")), dict(text=" "),
                    dict(transcript=""), dict(cancelled=lambda: True)):
            with self.assertRaises(RuntimeError):
                voice.synthesize(**{**self.args, **bad})
        with patch.dict(os.environ, {"DERS_VOICE_PYTHON": str(self.folder / "missing")}):
            self.assertFalse(voice.voice_installed())
            with self.assertRaises(RuntimeError):
                voice.synthesize(**self.args)
        self.assertFalse(self.out.exists())

    @patch.object(voice, "voice_installed", return_value=True)
    def test_worker_stream_and_temp_file(self, _):
        script = self.folder / "voice_worker.py"
        script.write_text(
            "import json,sys,wave\n"
            "job=json.load(sys.stdin)\n"
            "assert job['chunks']==['iyirmi beş sual.']\n"
            "with wave.open(job['output'],'wb') as f:\n"
            "    f.setparams((1,2,24000,0,'NONE','not compressed'))\n"
            "    f.writeframes(bytes(480))\n"
            "print('DERS:'+json.dumps({'message':'ok','fraction':1}))\n", encoding="utf-8")
        progress = []
        with patch.object(voice, "__file__", str(script)):
            voice.synthesize(**{**self.args, "progress": lambda a, b: progress.append((a, b))})
        self.assertEqual(progress, [(1, "ok")])
        with wave.open(str(self.out)) as wav:
            self.assertEqual(wav.getnframes(), 240)
        self.assertEqual(set(self.folder.iterdir()), {script, self.ref, self.out})

    @patch.object(voice, "voice_installed", return_value=True)
    def test_short_wav_preserves_existing_output(self, _):
        self.out.write_bytes(b"previous")

        def incomplete(job, *_):
            path = Path(job["output"])
            with wave.open(str(path), "wb") as audio:
                audio.setparams((1, 2, 24000, 0, "NONE", ""))
                audio.writeframes(bytes(480))
            path.write_bytes(path.read_bytes()[:-1])

        with patch.object(voice, "_run_worker", incomplete):
            with self.assertRaisesRegex(RuntimeError, "WAV"):
                voice.synthesize(**self.args)
        self.assertEqual(self.out.read_bytes(), b"previous")

    def test_invalid_worker_event(self):
        script = self.folder / "voice_worker.py"
        script.write_text("print('DERS:{invalid}')\n", encoding="utf-8")
        with patch.object(voice, "__file__", str(script)):
            with self.assertRaisesRegex(RuntimeError, "cavabı"):
                voice._run_worker({}, lambda *_: None, lambda: False)

    @patch.object(voice, "voice_installed", return_value=True)
    def test_cancel_kills_worker_and_discards_incomplete_audio(self, _):
        script = self.folder / "voice_worker.py"
        script.write_text(
            "import sys, time, json\n"
            "json.load(sys.stdin)\n"
            "print('DERS:'+json.dumps({'message':'ok','fraction':0.2}))\n"
            "time.sleep(8)\n", encoding="utf-8")
        events = []
        with patch.object(voice, "__file__", str(script)):
            with self.assertRaisesRegex(RuntimeError, "dayandırıldı"):
                voice.synthesize(**{**self.args, "progress": lambda a, b: events.append(a),
                                    "cancelled": lambda: bool(events)})
        self.assertEqual(events, [0.2])
        self.assertEqual(set(self.folder.iterdir()), {script, self.ref})
