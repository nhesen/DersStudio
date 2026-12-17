"""Integration tests using generated local fixtures; no model downloads required."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch

from studio import face_worker, video


def _ffmpeg(*args):
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", *args],
        check=True, timeout=30, capture_output=True,
    ).stdout


def _streams(path):
    data = subprocess.check_output(
        ["ffprobe", "-v", "error", "-of", "json", "-count_frames", "-show_streams", str(path)], timeout=15
    )
    return {s["codec_type"]: s for s in json.loads(data)["streams"]}


class ProgressTests(unittest.TestCase):
    def test_silent_lip_input_avoids_zero_normalization(self):
        audio = Mock()
        original = audio.prepare_audio
        face_worker.guard_silent_audio(audio)
        stereo = Mock(ndim=2)
        mono = stereo.mean.return_value
        mono.any.return_value = False
        self.assertIs(audio.prepare_audio(stereo), mono)
        original.assert_not_called()
        mono.any.return_value = True
        self.assertIs(audio.prepare_audio(stereo), original.return_value)
        original.assert_called_once_with(mono)

    def test_progress_tracks_processing_pass(self):
        seen = []
        update = video._progress(lambda value, _: seen.append(value), 0, 1, "FaceFusion", 2)
        update(b"\ranalysing: 100%|=======| 50/50 [00:01<00:00, 50frame/s, rate=0]")
        update(b"\rprocessing:  20%|=    | 10/50 [00:10<00:40, 1.00s/frame]")
        update(b"\rprocessing:  40%|==   | 20/50 [00:14<00:06, 5.00frame/s]")
        self.assertEqual(seen, [0, .2, .4])


@unittest.skipUnless(video.ffmpeg_ready(), "FFmpeg and ffprobe required")
class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="dərs videoları ")
        cls.addClassCleanup(temp.cleanup)
        folder = cls.folder = Path(temp.name)
        cls.teacher = folder / "müəllim.mp4"
        cls.audio = folder / "səs.wav"
        cls.slide = folder / "dərs.png"
        cls.movie = folder / "dərs.mp4"
        _ffmpeg("-f", "lavfi", "-i", "color=red:s=240x180:d=0.4:r=30", "-f", "lavfi",
                "-i", "anullsrc=d=0.4", "-c:v", "libx264", "-threads:v", "2", str(cls.teacher))
        _ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1.3",
                "-ar", "24000", str(cls.audio))
        _ffmpeg("-f", "lavfi", "-i", "color=blue:s=480x270:d=0.3",
                "-c:v", "libx264", "-threads:v", "2", str(cls.movie))
        _ffmpeg("-i", str(cls.movie), "-frames:v", "1", "-threads:v", "1", str(cls.slide))

    def setUp(self):
        self.output = self.folder / "out.mp4"
        self.output.unlink(missing_ok=True)
        self.log = []
        self.options = dict(
            video=self.teacher, audio=self.audio, portrait=None, background=None,
            lip_sync=False, output=self.output, cancelled=lambda: False,
            progress=lambda ratio, message: self.log.append(ratio),
        )

    def tearDown(self):
        self.assertFalse(any(self.folder.glob(".render-*")))

    def lip_samples(self, first, count, offset=0, audio=None):
        path = self.folder / "speech.wav"
        video._lip_track(audio or self.audio, path, first, count, offset, lambda: False)
        with wave.open(str(path), "rb") as w:
            self.assertEqual((w.getframerate(), w.getsampwidth(), w.getnchannels()), (16000, 2, 1))
            self.assertEqual(w.getnframes(), count * 640 + 3200)
            return w.readframes(w.getnframes())

    def test_lip_context_and_offsets_across_cuts(self):
        # Sample at 16 kHz so equality at a seek boundary is bit-exact.
        source = self.folder / "mono.wav"
        _ffmpeg("-i", str(self.audio), "-ar", "16000", str(source))
        original = source.read_bytes()
        for offset in (-200, -40, 0, 40, 200):
            with self.subTest(offset=offset):
                whole = self.lip_samples(0, 33, offset, source)
                left = self.lip_samples(0, 17, offset, source)
                right = self.lip_samples(17, 16, offset, source)
                self.assertEqual(left, whole[:len(left)])
                self.assertEqual(right, whole[17 * 640 * 2:])
                self.assertTrue(any(left[-3200 * 2:]))
                # A large positive offset can leave real speech in the final
                # lookahead. Test the boundary against the original waveform.
                with wave.open(str(source), "rb") as w:
                    raw = w.readframes(w.getnframes())
                offset_bytes = (video._LIP_DELAY_FRAMES + offset // 40) * 640 * 2
                expected = bytes(max(offset_bytes, 0)) + raw[max(-offset_bytes, 0):]
                self.assertEqual(whole, expected[:len(whole)].ljust(len(whole), b"\0"))
        self.assertEqual(original, source.read_bytes())

    def test_only_driver_shifts_one_frame(self):
        frame = 640 * 2
        normal = self.lip_samples(0, 25)
        later = self.lip_samples(0, 25, 40)
        earlier = self.lip_samples(0, 25, -40)
        self.assertEqual(later[frame:], normal[:-frame])
        self.assertEqual(earlier[:-frame], normal[frame:])
        self.assertFalse(any(later[:frame]))
        self.assertTrue(any(normal))

    def test_lip_track_after_end_is_full_silence(self):
        self.assertFalse(any(self.lip_samples(32, 1, -200)))

    def test_mp4_loops_to_narration(self):
        video.render(**self.options)
        streams = _streams(self.output)
        self.assertEqual(set(streams), {"video", "audio"})
        self.assertEqual(streams["video"]["codec_name"], "h264")
        self.assertEqual(streams["video"]["nb_frames"], streams["video"]["nb_read_frames"])
        self.assertEqual(streams["audio"]["codec_name"], "aac")
        for stream in streams.values():
            self.assertAlmostEqual(float(stream["duration"]), 1.3, delta=0.05)
        # The original recording is silent. Non-zero output verifies new audio mapping.
        samples = _ffmpeg("-i", str(self.output), "-vn", "-f", "s16le", "-")
        self.assertTrue(any(samples))
        self.assertEqual(self.log, sorted(self.log))
        self.assertEqual(self.log[-1], 1)

    def test_anamorphic_presenter_and_background_keep_display_shape(self):
        wide = self.folder / "widescreen.mp4"
        _ffmpeg("-i", str(self.teacher), "-an", "-vf", "setsar=4/3",
                "-c:v", "libx264", "-threads:v", "1", str(wide))
        self.assertEqual(_streams(wide)["video"]["display_aspect_ratio"], "16:9")
        for field in ("video", "background"):
            with self.subTest(field=field):
                video.render(**{**self.options, field: wide})
                out = _streams(self.output)["video"]
                self.assertEqual(out["sample_aspect_ratio"], "1:1")
                self.assertEqual(out["display_aspect_ratio"], "16:9")
                self.assertEqual((out["width"], out["height"]), (320, 180))

    def test_short_audio_trims_long_clip(self):
        short = self.folder / "short.wav"
        _ffmpeg("-i", str(self.audio), "-t", "0.2", str(short))
        video.render(**dict(self.options, audio=short))
        self.assertAlmostEqual(float(_streams(self.output)["video"]["duration"]), .2, delta=.04)

    def test_slide_and_video_inset(self):
        for background in (self.slide, self.movie):
            with self.subTest(background=background.name):
                video.render(**dict(self.options, background=background))
                data = _ffmpeg("-ss", "0.8", "-i", str(self.output), "-frames:v", "1",
                               "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
                self.assertEqual(len(data), 480 * 270 * 3)
                self.assertGreater(data[2], 200)  # upper-left blue slide
                self.assertGreater(data[(480 * 220 + 410) * 3], 200)  # red inset

    def test_unindexed_webm(self):
        live = self.folder / "browser.webm"
        live.write_bytes(_ffmpeg("-i", str(self.teacher), "-an", "-c:v", "libvpx",
                                 "-threads:v", "2", "-f", "webm", "-"))
        video.render(**dict(self.options, video=live))
        self.assertAlmostEqual(float(_streams(self.output)["video"]["duration"]), 1.3, delta=.05)

    def test_invalid_upload_preserves_output(self):
        self.output.write_bytes(b"preserve me")
        invalid = self.folder / "invalid.mp4"
        invalid.write_bytes(b"#EXTM3U\n#EXT-X-TARGETDURATION:5\n")
        with self.assertRaises(RuntimeError):
            video.render(**dict(self.options, video=invalid))
        self.assertEqual(self.output.read_bytes(), b"preserve me")

    def test_no_fallback_without_facefusion(self):
        with patch.object(video, "face_installed", return_value=False):
            for opt in (dict(lip_sync=True), dict(portrait=self.slide)):
                with self.assertRaisesRegex(RuntimeError, "FaceFusion"):
                    video.render(**dict(self.options, **opt))
                self.assertFalse(self.output.exists())

    def test_interrupt_cleanup(self):
        started = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, "dayandırıldı"):
            video._run(
                [sys.executable, "-c", "import time; time.sleep(30)"], folder=self.folder,
                cancelled=lambda: time.monotonic() - started > .1, message="unexpected", timeout=5,
            )
        self.assertLess(time.monotonic() - started, 5)

    def test_facefusion_adapter_and_chunking(self):
        # Exercise real subprocess boundaries, per-segment audio extraction,
        # and final concatenation, but stub the expensive ML part.
        (self.folder / "onnxruntime.py").write_text("def disable_telemetry_events(): pass")
        package = self.folder / "facefusion"
        package.mkdir()
        (package / "__init__.py").touch()
        (package / "audio.py").write_text("def prepare_audio(samples): return samples")
        (package / "choices.py").write_text("download_provider_set={'github': {'urls':['example']}}")
        helper = self.folder / "facefusion.py"
        helper.write_text(
            "import json,sys,shutil,pathlib\n"
            "from facefusion import choices\n"
            "assert choices.download_provider_set['github']['urls']==[]\n"
            "args=sys.argv[1:]\n"
            "assert args[0]=='headless-run'\n"
            "assert args[args.index('--processors')+1:args.index('--face-selector-mode')]=="
            "['face_swapper', 'lip_syncer']\n"
            "src=args[args.index('--source-paths')+1:args.index('--target-path')]\n"
            "assert len(src)==2 and all(pathlib.Path(p).is_file() for p in src)\n"
            "import wave\n"
            "with wave.open(src[1]) as f:\n"
            "    assert f.getnframes() in (16*640+3200,17*640+3200)\n"
            "with open('segments.log','a') as f: f.write('1')\n"
            "shutil.copyfile(args[args.index('--target-path')+1],args[args.index('--output-path')+1])\n",
            encoding="utf-8",
        )
        # 1.30 s spans 32.5 frames. The export must include the final dark
        # frame rather than rounding down and looping the opening white frame.
        change = self.folder / "change.mp4"
        _ffmpeg("-f", "lavfi", "-i",
                "color=white:s=240x180:r=25:d=1.6,drawbox=t=fill:color=black:enable='gte(t,0.2)'",
                "-c:v", "libx264", "-threads:v", "1", str(change))
        with patch.dict(os.environ, DERS_FACE_DIR=str(self.folder), DERS_FACE_PYTHON=sys.executable), \
                patch.object(video, "_CHUNK_SECONDS", .7), patch.object(video, "face_installed", return_value=True):
            video.render(**dict(self.options, video=change, lip_sync=True, portrait=self.slide))
        self.assertEqual((self.folder / "segments.log").read_text(), "11")
        pixels = _ffmpeg("-i", str(self.output), "-an", "-vf", "scale=1:1",
                         "-pix_fmt", "gray", "-f", "rawvideo", "-")
        self.assertEqual(len(pixels), 33)
        self.assertGreater(pixels[0], 200)
        self.assertLess(pixels[-1], 20)
        self.assertAlmostEqual(float(_streams(self.output)["video"]["duration"]), 1.3, delta=.05)
        self.assertEqual(self.log, sorted(self.log))
