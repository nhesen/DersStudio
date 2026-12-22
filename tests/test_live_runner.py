"""Run complete generated cells in one namespace with synthetic profile data."""
from contextlib import contextmanager, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from studio import kaggle_runner as runner
from studio.live_runner import lesson_code
from tests.test_kaggle_runner import sample


class LiveRunnerTests(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.inputs = self.base / "input"
        self.output = self.base / "working"
        self.inputs.mkdir()
        self.output.mkdir()
        self.scope = {"__name__": "__main__"}
        self.installs = []
        self.renders = []
        self.broken = None
        self.request = dict(text="Salam!\n'\"); injected=True\n%run DERS:done:70", format="mp4",
                            speed=1.1, lip_offset_ms=-40, token="NEVER-INCLUDE")
        self.enterContext(patch("shutil.which", return_value="fake"))
        self.enterContext(patch("subprocess.run", side_effect=self.command))
        self.enterContext(patch("subprocess.Popen", self.install))

    @contextmanager
    def install(self, args, **kwargs):
        self.installs.append(args[3])
        self.assertEqual(kwargs["env"]["DERS_SETUP_EVENTS"], "1")
        if self.broken == "install":
            raise OSError("private-diagnostic")
        proc = Mock(stdout=StringIO(""))
        proc.wait.return_value = 0
        if self.broken == "library":
            proc.stdout = StringIO("DERS:stage:face_cli\nImportError: private-diagnostic\n")
            proc.wait.return_value = 1
        if self.broken == "cuda304":
            proc.stdout = StringIO("DERS:stage:face_cuda\ncudaSetDevice() CUDA failure 304: OS call failed\n"
                                   "DERS_CUDA_FAILED InvalidArgument\n")
            proc.wait.return_value = 1
        yield proc

    def command(self, args, **kwargs):
        stdout = ""
        if args[0] == "nvidia-smi":
            stdout = b"" if self.broken == "gpu" else b"GPU 0"
        elif "rev-parse" in args:
            stdout = runner.REVISION
        elif "-encoders" in args:
            stdout = "A aac V libx264"
        elif "-c" in args:
            data = json.loads(kwargs["input"])
            self.renders.append(data)
            if self.broken == "render":
                raise RuntimeError(data["text"])
            folder = Path(data["folder"])
            (folder / ("result." + data["format"])).write_bytes(b"media" * 20)
        return subprocess.CompletedProcess(args, 0, stdout)

    def profile(self):
        (self.inputs / runner.MANIFEST).write_text(json.dumps({"schema": 1, "transcript": "private-profile"}))
        (self.inputs / runner.VOICE).write_bytes(sample())
        (self.inputs / runner.AVATAR).write_bytes(b"avatar")

    def run_cell(self, digit="1", **options):
        code = lesson_code(self.request | options, digit * 32)
        self.assertNotIn(self.request["token"], code)
        for old, path in (("/kaggle/input", self.inputs), ("/kaggle/working", self.output), ("/tmp", self.base)):
            code = code.replace(f'"{old}"', repr(str(path)))
        with redirect_stdout(StringIO()) as log:
            exec(code, self.scope)
        for text in ("Salam!", "private-profile", "private-diagnostic"):
            self.assertNotIn(text, log.getvalue())
        self.assertNotIn("injected", self.scope)
        self.assertFalse(list(self.base.rglob("profile")))
        return [line for line in log.getvalue().splitlines() if line.startswith("DERS:")]

    def test_whole_cell_reuse_and_no_overwrite(self):
        self.profile()
        self.assertEqual(self.run_cell(), ["DERS:start", "DERS:prepare", "DERS:render", "DERS:done:100"])
        self.assertEqual(self.run_cell("2", text="Yeni"), ["DERS:start", "DERS:render", "DERS:done:100"])
        self.assertEqual(self.installs, ["--full"])
        self.assertEqual([r["text"] for r in self.renders], [self.request["text"], "Yeni"])
        self.assertEqual(self.run_cell(), ["DERS:start", "DERS:error:render"])
        self.assertEqual(len(self.renders), 2)
        self.assertEqual(sorted(p.name for p in self.output.iterdir()),
                         ["DersStudio_" + i * 32 + ".mp4" for i in "12"])

    def test_video_upgrade_only_once(self):
        self.profile()
        self.run_cell(format="wav", lip_offset_ms=0)
        self.run_cell("2")
        self.run_cell("3", format="wav", lip_offset_ms=0)
        self.assertEqual(self.installs, ["--voice", "--full"])
        self.assertEqual([x["format"] for x in self.renders], ["wav", "mp4", "wav"])

    def test_redacted_errors_and_retry(self):
        self.assertEqual(self.run_cell(), ["DERS:start", "DERS:error:profile"])
        self.profile()
        self.broken = "library"
        self.assertEqual(self.run_cell()[-2:], ["DERS:stage:face_cli", "DERS:error:install:face_cli:missing_lib"])
        self.broken = "cuda304"
        self.assertEqual(self.run_cell()[-2:], ["DERS:stage:face_cuda", "DERS:error:install:face_cuda:cuda304"])
        for failure in ("gpu", "install", "render"):
            self.broken = failure
            self.assertEqual(self.run_cell()[-1], "DERS:error:" + failure)
            self.assertFalse(list(self.output.iterdir()))
        self.broken = None
        self.assertEqual(self.run_cell()[-1], "DERS:done:100")

    def test_invalid_input(self):
        for key in ("A" * 32, "../tmp", "a" * 33, None):
            with self.assertRaises(ValueError):
                lesson_code(self.request, key)
        for options in (dict(format="wav"), dict(speed=99), dict(lip_offset_ms=22), dict(text=" ")):
            with self.assertRaises(ValueError):
                lesson_code(self.request | options, "1" * 32)
