"""Offline transport tests. Neither Kaggle credentials nor a GPU are required."""
from datetime import timedelta
from enum import Enum
import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from studio import kaggle_api as kaggle


OWNER = "myaccount"
PROFILE = f"{OWNER}/my-private-profile"
SLUG = "dersstudio-a0b1c2d3e4f5"
REF = f"{OWNER}/{SLUG}"
JOB = f"{REF}/1"
SCRIPT = "print('Salam, əziz tələbələr!')"


class AuthenticationTests(unittest.TestCase):
    def test_lazy_authentication_no_interactive_login(self):
        sdk = MagicMock()
        api = sdk.KaggleApi.return_value
        api.authenticate.side_effect = SystemExit(1)
        with patch.dict(sys.modules, {"kaggle.api.kaggle_api_extended": sdk}), \
                patch("builtins.input", side_effect=AssertionError("prompt")):
            client = kaggle.KaggleClient()
            sdk.KaggleApi.assert_not_called()
            with self.assertRaisesRegex(kaggle.KaggleError, "daxil olun"):
                client.account()
            api.auth_login_cli.assert_not_called()
            api.authenticate.side_effect = None
            api.get_config_value.return_value = OWNER
            api.quota_view.return_value = SimpleNamespace()
            self.assertEqual(client.account(), {"username": OWNER, "remaining_hours": None})


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.client = kaggle.KaggleClient()
        self.api = MagicMock()
        self.enterContext(patch.object(kaggle, "_connect", return_value=(self.api, OWNER)))
        self.enterContext(patch.dict(sys.modules, {
            "kagglesdk.datasets.types.dataset_api_service": SimpleNamespace(
                ApiGetDatasetRequest=SimpleNamespace,
            )
        }))
        sdk = self.api.build_kaggle_client.return_value.__enter__.return_value
        self.lookup = sdk.datasets.dataset_api_client.get_dataset
        self.lookup.return_value = SimpleNamespace(ref=PROFILE, is_private=True)
        self.api.kernels_list.return_value = []
        self.response = SimpleNamespace(
            ref=REF, url="https://www.kaggle.com/code/" + REF, version_number=1,
            invalid_dataset_sources=[], error="",
        )
        self.api.kernels_push.return_value = self.response

    def submit(self):
        return self.client.submit(PROFILE, SLUG, SCRIPT)

    def test_account_checks_live_quota_and_handles_missing_fields(self):
        gpu = SimpleNamespace(total_time_allowed=timedelta(hours=8), time_used=timedelta(minutes=45))
        self.api.quota_view.return_value = SimpleNamespace(gpu_quota=gpu)
        self.assertEqual(self.client.account(), {"username": OWNER, "remaining_hours": 7.25})
        gpu.time_used = timedelta(hours=9)
        self.assertEqual(self.client.account()["remaining_hours"], 0.0)
        gpu.time_used = None
        self.assertIsNone(self.client.account()["remaining_hours"])
        self.api.quota_view.side_effect = RuntimeError("quota unavailable")
        self.assertIsNone(self.client.account()["remaining_hours"])
        self.api.kernels_list.assert_called_once_with(mine=True, page_size=1)
        self.api.kernels_list.side_effect = RuntimeError("secret credential")
        with self.assertRaises(kaggle.KaggleError) as error:
            self.client.account()
        self.assertNotIn("secret", str(error.exception))

    def test_suggestions_are_private_and_owned(self):
        self.api.dataset_list.return_value = [
            SimpleNamespace(ref="other/data", is_private=True),
            SimpleNamespace(ref=f"{OWNER}/public", is_private=False),
            SimpleNamespace(ref="https://www.kaggle.com/datasets/" + PROFILE, is_private=True),
            SimpleNamespace(ref=PROFILE, is_private=True),
            SimpleNamespace(ref="https://example.org/datasets/" + PROFILE, is_private=True),
        ]
        self.assertEqual(self.client.account()["datasets"], [PROFILE])
        self.api.dataset_list.assert_called_once_with(mine=True, search="DersStudio")
        self.api.dataset_list.side_effect = RuntimeError("offline")
        self.assertNotIn("datasets", self.client.account())

    def test_revoked_credentials_do_not_fall_back_to_cached_identity(self):
        failure = RuntimeError("secret")
        failure.response = SimpleNamespace(status_code=401)
        self.api.quota_view.side_effect = failure
        with self.assertRaisesRegex(kaggle.KaggleError, "daxil olun"):
            self.client.account()
        self.api.kernels_list.assert_not_called()

    def test_push_submits_only_private_script_and_pins_revision(self):
        captured = {}

        def push(folder, **options):
            path = Path(folder)
            captured.update(path=path, files=sorted(p.name for p in path.iterdir()), options=options,
                            code=(path / "run.py").read_text(encoding="utf-8"),
                            metadata=json.loads((path / "kernel-metadata.json").read_text(encoding="utf-8")))
            return self.response

        self.api.kernels_push.side_effect = push
        self.assertEqual(self.submit(), JOB)
        request = self.lookup.call_args.args[0]
        self.assertEqual((request.owner_slug, request.dataset_slug), tuple(PROFILE.split("/")))
        self.assertFalse(captured["path"].exists())
        self.assertEqual(captured["files"], ["kernel-metadata.json", "run.py"])
        self.assertEqual(captured["code"], SCRIPT)
        self.assertEqual(captured["options"], {"acc": "NvidiaTeslaT4", "timeout": "7200"})
        self.assertEqual(captured["metadata"], {
            "id": REF, "title": "DersStudio a0b1c2d3e4f5", "code_file": "run.py",
            "language": "python", "kernel_type": "script", "dataset_sources": [PROFILE],
            "is_private": True, "enable_gpu": True, "enable_internet": True,
        })

    def test_foreign_invalid_or_public_data_and_existing_job_never_push(self):
        for dataset in ["somebody/profile", "../profile", PROFILE + "/1", PROFILE + "\n"]:
            with self.subTest(dataset=dataset), self.assertRaises(kaggle.KaggleError):
                self.client.submit(dataset, SLUG, SCRIPT)
        for slug in ["old-notebook", SLUG + "/1", "../" + SLUG]:
            with self.subTest(slug=slug), self.assertRaises(kaggle.KaggleError):
                self.client.submit(PROFILE, slug, SCRIPT)
        self.lookup.assert_not_called()
        for data in (SimpleNamespace(is_private=False, ref=PROFILE),
                     SimpleNamespace(is_private=True, ref="someone/other"),
                     SimpleNamespace(ref=PROFILE)):
            self.lookup.return_value = data
            with self.assertRaises(kaggle.KaggleError):
                self.submit()
        self.lookup.return_value = SimpleNamespace(is_private=True, ref=PROFILE)
        self.api.kernels_list.return_value = [SimpleNamespace(ref=REF)]
        with self.assertRaises(kaggle.KaggleError):
            self.submit()
        self.api.kernels_push.assert_not_called()

    def test_push_errors_are_redacted_and_redirected_jobs_rejected(self):
        for updates in (dict(error="secret"), dict(invalid_dataset_sources=["secret"]),
                        dict(ref="elsewhere/" + SLUG), dict(version_number=2),
                        dict(ref="", url="https://example.org/code/" + REF),
                        dict(ref="", url="https://www.kaggle.com/code/elsewhere/" + SLUG)):
            self.api.kernels_push.return_value = SimpleNamespace(**(vars(self.response) | updates))
            with self.subTest(fields=list(updates)), self.assertRaises(kaggle.KaggleError) as error:
                self.submit()
            self.assertNotIn("secret", str(error.exception))
        self.response.ref = ""
        self.lookup.return_value.ref = "https://www.kaggle.com/datasets/" + PROFILE
        self.api.kernels_push.return_value = self.response
        self.assertEqual(self.submit(), JOB)

    def test_versioned_status_maps_every_sdk_state(self):
        states = {"QUEUED": "queued", "NEW_SCRIPT": "queued", "RUNNING": "running",
                  "COMPLETE": "complete", "ERROR": "error", "CANCEL_REQUESTED": "cancelled",
                  "CANCEL_ACKNOWLEDGED": "cancelled"}
        for state in Enum("KernelWorkerStatus", list(states)):
            self.api.kernels_status.return_value = SimpleNamespace(status=state)
            self.assertEqual(self.client.status(JOB), states[state.name])
            self.api.kernels_status.assert_called_with(JOB)
        self.api.kernels_status.return_value = SimpleNamespace(status="secret")
        with self.assertRaises(kaggle.KaggleError) as error:
            self.client.status(JOB)
        self.assertNotIn("secret", str(error.exception))

    def test_status_and_output_require_own_versioned_ref(self):
        for ref in [REF, REF + "/0", JOB.replace(OWNER, "foreign"), JOB + "/more", JOB + "\n"]:
            with self.subTest(ref=ref):
                with self.assertRaises(kaggle.KaggleError):
                    self.client.status(ref)
                with self.assertRaises(kaggle.KaggleError):
                    self.client.download(ref, Path("anything.wav"))
        with self.assertRaises(kaggle.KaggleError):
            self.client.download(JOB, Path("anything.html"))
        self.api.kernels_status.assert_not_called()
        self.api.kernels_output.assert_not_called()

    def test_only_requested_media_survives_staging(self):
        files = {"result.mp4": b"\0\0\0 ftypisomdata", "result.wav": b"RIFF\x18\0\0\0WAVEdata"}
        selected = []

        def output(ref, path, file_pattern, quiet):
            for name, data in files.items():
                if re.search(file_pattern, name):
                    selected.append(name)
                    Path(path, name).write_bytes(data)
            Path(path, "private.log").write_text("secret")
            Path(path, "extra.mp4").write_bytes(b"extra")

        self.api.kernels_output.side_effect = output
        for name, data in files.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                target = Path(folder, "final" + Path(name).suffix)
                self.client.download(JOB, target)
                self.assertEqual(self.api.kernels_output.call_args.args[0], JOB)
                self.assertEqual(list(target.parent.iterdir()), [target])
                self.assertEqual(target.read_bytes(), data)
        self.assertEqual(selected, list(files))

    def test_partial_bad_and_missing_downloads_preserve_existing_result(self):
        def partial(ref, path, **kwargs):
            Path(path, "result.wav").write_bytes(b"RIFF\x18\0\0\0WAVEdata")
            raise IOError("https://secret-signed-url")

        def invalid(ref, path, **kwargs):
            Path(path, "result.wav").write_bytes(b"<html>not audio</html>")

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, "final.wav")
            target.write_bytes(b"existing")
            for effect in [partial, invalid, None]:
                self.api.kernels_output.side_effect = effect
                with self.assertRaises(kaggle.KaggleError) as error:
                    self.client.download(JOB, target)
                self.assertNotIn("secret", str(error.exception))
                self.assertEqual(target.read_bytes(), b"existing")
                self.assertEqual(list(target.parent.iterdir()), [target])
