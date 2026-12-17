"""Validate checksums, resumable downloads and incomplete archives without web access."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import weights


class WeightTests(TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.dest = Path(home.name) / "speech.onnx"
        self.part = self.dest.with_suffix(".onnx.part")
        self.entry = {"file": self.dest.name, "size": 6, "sha256": sha256(b"abcdef").hexdigest(),
                      "repo": "models-3.3.0"}

    def test_manifest(self):
        for kind, count in [("face", 26), ("voice", 8)]:
            entries = json.loads((weights.HERE / f"{kind}-files.json").read_text())
            self.assertEqual(len({e["file"] for e in entries}), count)
            for e in entries:
                self.assertRegex(e["sha256"], "^[0-9a-f]{64}$")
                self.assertGreater(e["size"], 0)
                for url in weights.sources(e):
                    self.assertTrue(url.startswith(("https://github.com/", "https://huggingface.co/")))
                    self.assertTrue(url.endswith("/" + Path(e["file"]).name))

    @patch.object(weights, "urlopen")
    def test_resume_and_cache(self, get):
        self.part.write_bytes(b"abc")
        response = BytesIO(b"def")
        response.status, response.headers = 206, {"Content-Range": "bytes 3-5/6"}
        get.return_value = response
        weights.obtain(self.dest, self.entry)
        self.assertEqual(get.call_args.args[0].get_header("Range"), "bytes=3-")
        self.assertFalse(self.part.exists())
        self.assertEqual(self.dest.read_bytes(), b"abcdef")
        weights.obtain(self.dest, self.entry)
        get.assert_called_once()

    @patch.object(weights.time, "sleep")
    @patch.object(weights, "download")
    def test_bad_download_preserves_existing(self, download, _):
        self.dest.write_bytes(b"old")
        download.side_effect = lambda url, file, size: file.write_bytes(b"123456")
        with self.assertRaises(RuntimeError):
            weights.obtain(self.dest, self.entry)
        self.assertFalse(self.part.exists())
        self.assertEqual(self.dest.read_bytes(), b"old")

    @patch.object(weights, "urlopen")
    def test_full_response_ignores_range(self, get):
        self.part.write_bytes(b"ab")
        response = BytesIO(b"abcdef")
        response.status = 200
        get.return_value = response
        weights.obtain(self.dest, self.entry)
        self.assertEqual(self.dest.read_bytes(), b"abcdef")

    @patch.object(weights, "urlopen")
    def test_completed_partial_recovered_offline(self, get):
        self.part.write_bytes(b"abcdef")
        weights.obtain(self.dest, self.entry)
        get.assert_not_called()
        self.assertEqual(self.dest.read_bytes(), b"abcdef")
        self.assertFalse(self.part.exists())

    @patch.object(weights.shutil, "disk_usage")
    @patch.object(weights, "urlopen")
    def test_resume_requires_only_remaining_space(self, get, usage):
        usage.return_value.free = 100_000_003
        self.part.write_bytes(b"abc")
        response = BytesIO(b"def")
        response.status, response.headers = 206, {"Content-Range": "bytes 3-5/6"}
        get.return_value = response
        weights.obtain(self.dest, self.entry)
        self.assertEqual(self.dest.read_bytes(), b"abcdef")

    @patch.object(weights, "urlopen")
    def test_interrupted_read_tries_second_source(self, get):
        from http.client import IncompleteRead
        response = BytesIO(b"abcdef")
        response.status = 200
        get.side_effect = [IncompleteRead(b""), response]
        weights.obtain(self.dest, self.entry)
        self.assertEqual(self.dest.read_bytes(), b"abcdef")

    @patch.object(weights, "obtain")
    def test_failed_repair_invalidates_voice_marker(self, obtain):
        mark = self.dest.parent / ".complete"
        mark.write_text("LocalDoc")
        obtain.side_effect = RuntimeError("offline")
        with self.assertRaisesRegex(RuntimeError, "offline"):
            weights.prepare("voice", self.dest.parent)
        self.assertFalse(mark.exists())
