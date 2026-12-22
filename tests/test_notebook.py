"""Exercise the interactive fallback without network access or GPU allocation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from studio import kaggle_runner as runner
from studio.notebook import build_notebook
from tests.test_app import IsolatedClient
from tests.test_kaggle_runner import sample


class InteractiveTests(IsolatedClient):
    request = dict(text="Salam, əziz tələbələr!", speed=1.05, format="mp4", lip_offset_ms=-40)

    def test_export_is_local_and_quoted(self):
        text = """Şəxsi mətn. '"; \\n
%run other
raise RuntimeError()
'''"""
        form = dict(self.request, text=text, dataset="teacher/secretdataset", name="Private Lesson")
        with patch("studio.cloud.KaggleClient") as client:
            result = self.post("kaggle/notebook", data=form)
            client.assert_not_called()
        self.assertEqual(result.status_code, 200)
        self.assertIn(".ipynb", result.headers["content-disposition"])
        for private in (self.headers["X-Ders-Token"], form["dataset"], form["name"]):
            self.assertNotIn(private, result.text)
        data = result.json()
        self.assertEqual(data["nbformat"], 4)
        self.assertFalse(self.state()["jobs"])
        netice, ders = Mock(), Mock()
        exec("".join(data["cells"][-1]["source"]), dict(netice=netice, ders=ders))
        ders.assert_called_once_with(text, "mp4", 1.05, -40)
        netice.assert_called_once_with(ders.return_value)

    def test_invalid_settings_and_token(self):
        self.assertEqual(self.client.post("/api/kaggle/notebook", data=self.request).status_code, 403)
        for bad in (dict(text=" "), dict(text="a" * 30001), dict(format="wav"), dict(format="mp3"),
                    dict(lip_offset_ms=33), dict(speed="nan"), dict(speed=3)):
            with self.subTest(bad=list(bad)):
                r = self.post("kaggle/notebook", data=self.request | bad)
                self.assertEqual(r.status_code, 400)
        self.assertEqual(self.post("kaggle/notebook", data=dict(text="Səs", format="wav")).status_code, 200)

    def test_repeat_lessons_without_reinstall_or_profile_leaks(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        inputs, out = base / "in", base / "out"
        inputs.mkdir()
        out.mkdir()
        scope = dict(__name__="__main__")
        setup = "".join(build_notebook(self.request)["cells"][1]["source"])
        with patch("tempfile.mkdtemp", return_value=str(base)):
            exec(setup, scope)
        prepare, render = Mock(), Mock()
        scope.update(prepare=prepare, render_prepared=render)
        ders = scope["ders"]
        with self.assertRaisesRegex(ValueError, "Add Input"):
            ders("Mətn", "mp4", 1.0, -40, inputs, out)
        prepare.assert_not_called()
        (inputs / runner.MANIFEST).write_text(json.dumps(dict(schema=1, transcript="Salam")))
        (inputs / runner.VOICE).write_bytes(sample())
        (inputs / runner.AVATAR).write_bytes(b"test")
        files = [ders("İlk", "wav", 1.0, 0, inputs, out)]
        for text in ("Bir", "İki"):
            files.append(ders(text, "mp4", 1.0, -40, inputs, out))
        self.assertEqual([c.args[1] for c in prepare.call_args_list], [False, True])
        self.assertEqual([c.args[0]["text"] for c in render.call_args_list], ["İlk", "Bir", "İki"])
        self.assertTrue(all(not c.args[1].exists() for c in render.call_args_list))
        self.assertEqual(len(set(files)), 3)
        self.assertTrue(all(p.parent == out for p in files))
