"""Contract tests using a mocked transport, with no VoiceStudio install or network access."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import httpx

from studio import external

_VOICE = {"type": "profile", "voice_id": "ab12cd34", "name": "Müəllim"}
_PCM = b"\x01\x00" * 2400


class VoiceStudioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output = Path(self.tmp.name, "out.wav")
        self.events = []
        self.calls = []
        self.enterContext(patch.dict(os.environ, {"DERS_VS_PORT": "3999", "DERS_VS_KEY": "secret"}))

    def attach(self, handler):
        cls = httpx.AsyncClient

        def factory(**opts):
            self.assertFalse(opts["trust_env"])
            self.assertFalse(opts["follow_redirects"])
            return cls(transport=httpx.MockTransport(handler), **opts)

        self.enterContext(patch.object(external.httpx, "AsyncClient", factory))

    def render(self, **kwargs):
        default = dict(voice_id=_VOICE["voice_id"], speed=1.1, text="Salam, tələbələr!",
                       output=self.output, progress=lambda f, s: self.events.append(f),
                       cancelled=lambda: False)
        external.synthesize(**(default | kwargs))

    def test_profile_filtering_and_identity(self):
        def api(request):
            self.assertEqual(request.url, "http://127.0.0.1:3999/v1/audio/voices")
            self.assertEqual(request.headers["Authorization"], "Bearer secret")
            self.assertEqual(request.method, "GET")
            self.calls.append(request.url.path)
            return httpx.Response(200, json={"voices": [
                _VOICE, dict(_VOICE, type="openai_alias"), dict(_VOICE, type="gallery"),
                dict(_VOICE, voice_id="alloy"), dict(_VOICE, voice_id="../"),
                {"type": "profile", "id": "cd34ab12", "name": _VOICE["name"]},
                {"id": "unknown", "name": "unknown"}, None,
            ]})
        self.attach(api)
        self.assertEqual(external.voices(), [
            {"name": "Müəllim", "id": "ab12cd34"}, {"name": "Müəllim", "id": "cd34ab12"},
        ])
        for invalid in ("unknown", "alloy", "Müəllim"):
            with self.assertRaisesRegex(RuntimeError, "tapılmadı"):
                self.render(voice_id=invalid)
        self.assertEqual(len(self.calls), 4)
        self.assertFalse(self.output.exists())

    def test_chunked_pcm_assembly_and_language(self):
        def api(request):
            if request.method == "GET":
                return httpx.Response(200, json={"voices": [_VOICE]})
            self.assertEqual(request.url.path, "/v1/audio/speech")
            body = json.loads(request.content)
            self.assertEqual(body["model"], "omnivoice")
            self.assertEqual(body["language"], "az")
            self.assertEqual(body["voice"], _VOICE["voice_id"])
            self.assertEqual(body["response_format"], "pcm")
            self.assertEqual(body["speed"], 1.1)
            self.calls.append(body["input"])
            return httpx.Response(200, content=_PCM, headers={"Content-Type": "audio/pcm"})
        self.attach(api)
        self.render(text="Bu 25-ci dərsdir. " * 300)
        self.assertGreater(len(self.calls), 1)
        self.assertTrue(all(0 < len(part) <= 4096 for part in self.calls))
        self.assertEqual(" ".join(self.calls), ("Bu iyirmi beşinci dərsdir. " * 300).strip())
        self.assertEqual(self.events[-1], 1.0)
        with wave.open(str(self.output)) as audio:
            self.assertEqual(audio.getparams()[:3], (1, 2, 24000))
            self.assertEqual(audio.readframes(audio.getnframes()), bytes(2 * 3840).join([_PCM] * len(self.calls)))

    def test_no_redirects_or_key_in_messages(self):
        def api(request):
            self.calls.append(request.url.host)
            return httpx.Response(307, headers={"location": "https://invalid.example/private"},
                                  text="secret")
        self.attach(api)
        with self.assertRaisesRegex(RuntimeError, "307") as error:
            external.voices()
        self.assertNotIn("secret", str(error.exception))
        self.assertEqual(self.calls, ["127.0.0.1"])
        os.environ["DERS_VS_PORT"] = "80@invalid.example"
        with self.assertRaisesRegex(RuntimeError, "port"):
            external.voices()
        self.assertEqual(len(self.calls), 1)

    def test_partial_output_is_never_exposed(self):
        self.output.write_bytes(b"previous")
        def api(request):
            if request.method == "GET":
                return httpx.Response(200, json={"voices": [_VOICE]})
            self.calls.append(request)
            data = _PCM if len(self.calls) == 1 else b"x"
            return httpx.Response(200, content=data, headers={"content-type": "audio/pcm"})
        self.attach(api)
        with self.assertRaisesRegex(RuntimeError, "natamam"):
            self.render(text="Birinci hissə.\nİkinci hissə.")
        self.assertEqual(self.output.read_bytes(), b"previous")
        with patch.object(external, "_CHUNK_LIMIT", 0):
            with self.assertRaisesRegex(RuntimeError, "böyükdür"):
                self.render()
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])

    def test_silent_audio_and_exact_duration_limit(self):
        data = _PCM

        def api(request):
            if request.method == "GET":
                return httpx.Response(200, json={"voices": [_VOICE]})
            return httpx.Response(200, content=data, headers={"content-type": "audio/pcm"})

        self.attach(api)
        with patch.object(external, "_MAX_AUDIO", len(_PCM)):
            self.render()
            previous = self.output.read_bytes()
            with self.assertRaisesRegex(RuntimeError, "iki saat"):
                self.render(text="Salam.\nSağ olun.")
        data = bytes(len(_PCM))
        with self.assertRaisesRegex(RuntimeError, "səssiz"):
            self.render()
        self.assertEqual(self.output.read_bytes(), previous)

    def test_cancel_while_waiting_for_audio(self):
        async def api(request):
            if request.method == "GET":
                return httpx.Response(200, json={"voices": [_VOICE]})
            self.calls.append(request)
            await asyncio.sleep(2)
            self.fail("Request should be cancelled")

        self.attach(api)
        with self.assertRaisesRegex(RuntimeError, "dayandırıldı"):
            self.render(cancelled=lambda: bool(self.calls))
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
