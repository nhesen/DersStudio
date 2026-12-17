"""Offline installer checks. The project folder may contain Unicode and spaces."""
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import bootstrap


class SetupTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "Müəllim [01]"
        self.venv = self.root / ".venv"
        self.py = self.venv / bootstrap.PYTHON
        self.py.parent.mkdir(parents=True)
        self.py.touch()
        (self.venv / "pyvenv.cfg").write_text("test")
        self.req = self.root / "requirements.txt"
        self.req.write_text("fastapi")
        self.marker = self.venv / ".dersstudio-core"
        self.recipe = hashlib.sha256(self.req.read_bytes()).hexdigest()
        self.enterContext(patch.object(bootstrap, "ROOT", self.root))

    @patch.object(bootstrap, "run")
    @patch.object(bootstrap.subprocess, "run")
    def test_missing_pip_repaired_in_existing_venv(self, probe, run):
        probe.return_value.returncode = 3
        self.assertEqual(bootstrap.environment(self.venv), self.py)
        run.assert_any_call(self.py, "-I", "-m", "ensurepip", "--upgrade")
        self.assertEqual(run.call_args.args[:3], (self.py, "-I", "-c"))

    @patch.object(bootstrap, "run")
    @patch.object(bootstrap.subprocess, "run")
    def test_incomplete_venv_cannot_install_into_base_python(self, probe, run):
        probe.return_value.returncode = 2
        with self.assertRaisesRegex(RuntimeError, "mühiti"):
            bootstrap.environment(self.venv)
        run.assert_not_called()

    @patch.object(bootstrap, "install")
    @patch.object(bootstrap.subprocess, "run")
    def test_broken_core_repaired_despite_stamp(self, probe, install):
        self.marker.write_text(self.recipe)
        probe.return_value.returncode = 1
        bootstrap.core(self.py)
        install.assert_called_once_with(self.py, "--force-reinstall", "-r", self.req)
        self.assertTrue(probe.call_args.kwargs["check"])

    @patch.object(bootstrap, "install")
    @patch.object(bootstrap.subprocess, "run")
    def test_healthy_cache_does_not_reinstall(self, probe, install):
        probe.return_value.returncode = 0
        bootstrap.core(self.py)
        self.assertEqual(self.marker.read_text(), self.recipe)
        bootstrap.core(self.py)
        install.assert_called_once_with(self.py, "-r", self.req)

    @patch.object(bootstrap, "install")
    @patch.object(bootstrap.subprocess, "run")
    def test_failed_repair_does_not_publish_new_stamp(self, probe, install):
        probe.side_effect = [subprocess.CompletedProcess([], 1), subprocess.CalledProcessError(1, [])]
        with self.assertRaises(subprocess.CalledProcessError):
            bootstrap.core(self.py)
        self.assertFalse(self.marker.exists())
