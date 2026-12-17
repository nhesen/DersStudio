"""Exercise the NVIDIA setup path without a GPU, network or model downloads."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from scripts import bootstrap, weights
from studio import face_worker, video, voice


class AccelerationTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.tools = self.root / ".tools"
        self.face = self.tools / "facefusion"
        self.face.mkdir(parents=True)
        self.enterContext(patch.multiple(bootstrap, ROOT=self.root, TOOLS=self.tools, FACE=self.face))
        self.enterContext(patch.object(video, "_ROOT", self.root))
        self.enterContext(patch.dict(os.environ, DERS_FACE_PYTHON="", DERS_FACE_DIR=""))
        (self.face / ".dersstudio-revision").write_text(bootstrap.FACE_SHA)
        (self.face / "requirements.txt").write_text("onnxruntime==1.31.0\nonnx==1.23.2\n")

    def test_cuda_preflight_rejects_cpu_runtime(self):
        ort = Mock()
        ort.get_available_providers.return_value = ["CPUExecutionProvider"]
        with self.assertRaisesRegex(RuntimeError, "CUDAExecutionProvider"):
            face_worker.check_cuda(ort)
        ort.InferenceSession.assert_not_called()

    def test_selection_persists_and_external_python_is_independent(self):
        py = self.root / ".face-cuda-venv" / bootstrap.PYTHON
        bootstrap.select_face(py, True)
        self.assertTrue(video.face_cuda())
        os.environ.pop("DERS_FACE_PYTHON")
        self.assertEqual(video._face_paths()[1], py)
        with patch.dict(os.environ, DERS_FACE_PYTHON=str(self.root / "other-python")):
            self.assertFalse(video.face_cuda())
        cpu = self.root / ".face-venv" / bootstrap.PYTHON
        bootstrap.select_face(cpu, False)
        os.environ.pop("DERS_FACE_PYTHON")
        self.assertFalse(video.face_cuda())
        self.assertEqual(video._face_paths()[1], cpu)

    @patch.object(bootstrap.shutil, "which", return_value="curl")
    @patch.object(bootstrap.subprocess, "check_output", return_value=b"12")
    @patch.object(bootstrap.subprocess, "run")
    @patch.object(bootstrap, "install")
    @patch.object(bootstrap, "environment")
    def test_gpu_install_isolated_and_no_activation_on_failed_probe(self, env, install, run, *_):
        py = self.root / ".face-cuda-venv" / bootstrap.PYTHON
        env.return_value = py

        def fake_run(args, **kwargs):
            if "--check-cuda" in args:
                raise subprocess.CalledProcessError(1, args)
        run.side_effect = fake_run
        with self.assertRaisesRegex(RuntimeError, "CUDA"):
            bootstrap.face(True)
        env.assert_called_once_with(self.root / ".face-cuda-venv")
        self.assertIn("onnxruntime-gpu[cuda,cudnn]==1.24.4", install.call_args.args)
        self.assertNotIn("onnxruntime==1.31.0", install.call_args.args)
        self.assertFalse(video.face_cuda())

    @patch.object(bootstrap, "ensure_media")
    @patch.object(bootstrap, "core")
    @patch.object(bootstrap, "environment")
    @patch.object(bootstrap, "face")
    @patch.object(bootstrap, "prepare", side_effect=RuntimeError("interrupted"))
    def test_failed_download_preserves_previous_choice(self, prepare, face, *_):
        with patch("sys.argv", ["bootstrap.py", "--face", "--cuda", "--setup-only"]), \
             patch.object(bootstrap.platform, "machine", return_value="AMD64"), patch("sys.platform", "linux"):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                bootstrap.main()
        face.assert_called_once_with(True)
        self.assertFalse(video.face_cuda())

    def test_missing_or_truncated_weights_never_show_as_ready(self):
        self.enterContext(patch.object(weights, "HERE", self.root))
        self.enterContext(patch.object(voice, "_LOCALDOC", self.tools))
        self.enterContext(patch.dict(os.environ, DERS_LOCALDOC_MODEL=""))
        self.enterContext(patch.object(video.shutil, "which", return_value="curl"))
        for kind in ("face", "voice"):
            (self.root / f"{kind}-files.json").write_text('[{"file":"model","size":4}]')
        (self.tools / ".complete").touch()
        (self.face / "facefusion.py").touch()
        py = video._face_paths()[1]
        py.parent.mkdir(parents=True)
        py.touch()
        models = self.face / ".assets" / "models"
        models.mkdir(parents=True)
        for chunk in (b"", b"abcd", b"abc"):
            (models / "model").write_bytes(chunk)
            (self.tools / "model").write_bytes(chunk)
            self.assertEqual(video.face_installed(), len(chunk) == 4)
            self.assertEqual(voice.localdoc_incomplete(), len(chunk) != 4)
