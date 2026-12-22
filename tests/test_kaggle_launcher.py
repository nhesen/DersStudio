"""Exercise the desktop launcher without a browser, credentials or network."""
from pathlib import Path
import subprocess
from unittest import TestCase
from unittest.mock import Mock, patch

from scripts import bootstrap


def result(code):
    return subprocess.CompletedProcess([], code)


class KaggleLauncherTests(TestCase):
    def setUp(self):
        self.py = Path("Müəllim [01]") / bootstrap.PYTHON
        self.run = self.enterContext(patch.object(bootstrap.subprocess, "run"))
        self.install = self.enterContext(patch.object(bootstrap, "install"))

    def test_unattended_install_never_authenticates(self):
        self.run.return_value = result(1)
        bootstrap.kaggle_setup(self.py, interactive=False)
        self.install.assert_called_once_with(self.py, "kaggle==2.2.6")
        self.run.assert_called_once()

    def test_existing_credentials_do_not_trigger_login(self):
        self.run.side_effect = [result(0), result(0)]
        bootstrap.kaggle_setup(self.py, interactive=True)
        self.install.assert_not_called()
        self.assertEqual(self.run.call_count, 2)
        self.assertEqual(self.run.call_args.kwargs["stdout"], subprocess.DEVNULL)

    def test_first_login_uses_official_cli_then_checks_credentials(self):
        self.run.side_effect = [result(0), result(11), result(0), result(0)]
        bootstrap.kaggle_setup(self.py, interactive=True)
        self.assertEqual(self.run.call_count, 4)
        login = self.run.call_args_list[2]
        self.assertEqual(login.args[0], [self.py, "-I", "-m", "kaggle", "auth", "login"])
        self.assertEqual(login.kwargs["stderr"], subprocess.DEVNULL)

    def test_cancelled_or_timed_out_login_still_opens_studio(self):
        for error in (KeyboardInterrupt(), subprocess.TimeoutExpired("login", 240)):
            self.run.side_effect = [result(0), result(11), error]
            with self.subTest(error=type(error)), patch("builtins.print") as log:
                bootstrap.kaggle_setup(self.py, interactive=True)
                self.assertIn("Studiya açılır", log.call_args.args[0])

    def test_launcher_skips_local_models_and_keeps_port(self):
        with patch("sys.argv", ["bootstrap.py", "--kaggle", "--no-browser", "--port", "8844"]), \
             patch.multiple(bootstrap, ensure_media=Mock(), environment=Mock(return_value=self.py),
                            core=Mock(), kaggle_setup=Mock(), prepare=Mock(), voice=Mock(), face=Mock(),
                            run=Mock()):
            bootstrap.main()
            bootstrap.ensure_media.assert_called_once()
            bootstrap.kaggle_setup.assert_called_once_with(self.py, interactive=False)
            bootstrap.prepare.assert_not_called()
            bootstrap.voice.assert_not_called()
            bootstrap.face.assert_not_called()
            bootstrap.run.assert_called_once_with(self.py, "run.py", "--port", "8844", "--no-browser")
