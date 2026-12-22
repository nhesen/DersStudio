"""Low-memory CUDA routing and real FFmpeg renders with synthetic media."""

import os
import shutil
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from studio import video
from tests.test_video import _ffmpeg, _streams


@patch.dict(os.environ, DERS_LOW_VRAM="1")
class LowVramVideoTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def test_display_size_rotation_anamorphic_and_insets(self):
        def info(w, h, **extra):
            return {"streams": [dict(codec_type="video", width=w, height=h, **extra)]}

        self.assertEqual(video._size(info(3840, 2160)), (1280, 720))
        self.assertEqual(video._size(info(1080, 1920)), (720, 1280))
        self.assertEqual(video._size(info(1440, 1080, sample_aspect_ratio="4:3",
                                          side_data_list=[{"rotation": -90}])), (720, 1280))
        self.assertEqual(video._size(info(1600, 1200)), (960, 720))
        self.assertEqual(video._size(info(240, 180)), (240, 180))
        self.assertEqual(video._size(info(1080, 1920), 384, 216), (120, 216))
        with patch.dict(os.environ, DERS_LOW_VRAM="0"):
            self.assertEqual(video._size(info(3840, 2160)), (1920, 1080))
            self.assertEqual(video._size(info(1080, 1920)), (1080, 1920))

    def test_cuda_required_for_face_processing(self):
        with patch.object(video, "face_cuda", return_value=False), patch.object(video, "_run") as run:
            with self.assertRaisesRegex(RuntimeError, "--face --cuda"):
                video._process_face(Path("a.mp4"), Path("b.wav"), None, True, self.folder,
                                    {}, 1.0, lambda *_: None, lambda: False)
            run.assert_not_called()

    def test_failed_preflight_recommends_gpu_setup(self):
        with self.assertRaisesRegex(RuntimeError, "--face --cuda"):
            video._run([sys.executable, "-c", "print('DERS_CUDA_FAILED'); raise SystemExit(1)",
                        "--execution-providers", "cuda"],
                       folder=self.folder, cancelled=lambda: False, message="unexpected")

    def test_cuda_oom_and_cpu_retry_are_reported_even_on_success(self):
        for log, error in (
            ("CUDA failure 2: out of memory", "VRAM"),
            ("CUDNN_STATUS_ALLOC_FAILED", "VRAM"),
            ("Failed to allocate memory for requested buffer", "VRAM"),
            ("Falling back to ['CPUExecutionProvider'] and retrying.", "CPU"),
        ):
            # Split the diagnostic across log blocks, then bury it before EOF.
            with self.subTest(log=log), self.assertRaisesRegex(RuntimeError, error):
                video._run([sys.executable, "-c", "import sys; print('x'*65530 + sys.argv[1] + 'y'*65536)",
                            log, "--execution-providers", "cuda"],
                           folder=self.folder, cancelled=lambda: False, message="unexpected")

    @skipUnless(video.ffmpeg_ready(), "FFmpeg and ffprobe required")
    def test_low_vram_segments_and_final_media(self):
        source, audio, output = (self.folder / name for name in ("source.mp4", "speech.wav", "out.mp4"))
        _ffmpeg("-f", "lavfi", "-i", "color=blue:s=1920x1080:r=25:d=0.6",
                "-c:v", "libx264", "-threads:v", "2", str(source))
        _ffmpeg("-f", "lavfi", "-i", "sine=frequency=410:sample_rate=16000:duration=12.04", str(audio))
        run = video._run
        counts, tracks = [], []

        def process(command, **kwargs):
            if "headless-run" not in command:
                return run(command, **kwargs)

            def option(name):
                return command[command.index(name) + 1]

            self.assertEqual(option("--execution-providers"), "cuda")
            self.assertEqual(option("--execution-thread-count"), "1")
            self.assertEqual(option("--video-memory-strategy"), "strict")
            self.assertNotIn("--face-detector-size", command)
            self.assertEqual(option("--processors"), "lip_syncer")
            target = option("--target-path")
            stream = _streams(target)["video"]
            self.assertEqual((stream["width"], stream["height"]), (1280, 720))
            counts.append(int(stream["nb_read_frames"]))
            with wave.open(option("--source-paths")) as wav:
                self.assertEqual(wav.getnframes(), counts[-1] * 640 + 3200)
                tracks.append(wav.readframes(wav.getnframes()))
            # Substitute only the model inference for this CPU-only test.
            shutil.copyfile(target, option("--output-path"))
            return b""

        with patch.object(video, "_run", side_effect=process), \
                patch.object(video, "face_installed", return_value=True), \
                patch.object(video, "face_cuda", return_value=True):
            video.render(video=source, audio=audio, output=output, portrait=None, background=None,
                         lip_sync=True, progress=lambda *_: None, cancelled=lambda: False)
        self.assertEqual(counts, [150, 151])
        self.assertEqual(tracks[0][-6400:], tracks[1][:6400])
        streams = _streams(output)
        self.assertEqual((streams["video"]["width"], streams["video"]["height"]), (1280, 720))
        self.assertEqual(int(streams["video"]["nb_read_frames"]), 301)
        for stream in ("video", "audio"):
            self.assertAlmostEqual(float(streams[stream]["duration"]), 12.04, delta=.04)
        self.assertFalse(any(self.folder.glob(".render-*")))
