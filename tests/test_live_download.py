"""Read-only Jupyter result recovery with simulated HTTP responses."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from studio import jupyter

TOKEN = "offline-test-token.123456789"
URL = f"https://{jupyter.HOST}/k/123/{TOKEN}/proxy"
NAME = "DersStudio_" + "a" * 32 + ".mp4"
PAYLOAD = b"mock-lesson" * 10


def response(data=PAYLOAD, *, status=200, length=None):
    stream = BytesIO(data)
    stream.status = status
    stream.headers = {} if length is None else {"Content-Length": str(length)}
    return stream


class RecoveryTests(TestCase):
    def setUp(self):
        self.session = jupyter.Session(URL)
        self.http = self.enterContext(patch.object(jupyter.http.client, "HTTPSConnection")).return_value
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.target = self.folder / "output.mp4"

    def recover(self, stopped=lambda: False):
        return self.session.recover_file(NAME, self.target, stopped)

    def test_metadata_uses_only_readonly_candidate_paths_and_no_body(self):
        ready = response(length=len(PAYLOAD))
        self.http.getresponse.side_effect = [response(status=404), response(status=404), ready]
        self.assertEqual(self.session.result_size(NAME), len(PAYLOAD))
        self.assertEqual(ready.tell(), 0)
        routes = []
        for request in self.http.request.call_args_list:
            method, path = request.args
            self.assertEqual(method, "GET")
            self.assertIsNone(request.kwargs["body"])
            routes.append(path.split("/proxy/")[-1])
        self.assertEqual(routes, ["files/" + root + NAME for root in ("", "working/", "kaggle/working/")])

    def test_missing_no_replay_and_distinct_normal_download_error(self):
        self.http.getresponse.return_value = response(status=404)
        self.assertFalse(self.recover())
        self.assertEqual(self.http.request.call_count, 3)
        self.assertIsNone(self.session.result_size(NAME))
        with self.assertRaises(jupyter.SessionError):
            self.session.download(NAME, self.target, len(PAYLOAD), lambda: False)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_credentials_and_invalid_names_do_not_leave_client(self):
        for wrong in (None, NAME + "?k=" + TOKEN, "../" + NAME, NAME.upper(), NAME[:-3] + "mov"):
            with self.assertRaises(jupyter.SessionError) as error:
                self.session.recover_file(wrong, self.target, lambda: False)
            self.assertNotIn(TOKEN, str(error.exception))
        with self.assertRaises(jupyter.TrackingStopped):
            self.recover(lambda: True)
        self.http.request.assert_not_called()

    def test_no_length_and_size_limits(self):
        self.http.getresponse.side_effect = [response(), response()]
        self.assertIsNone(self.session.result_size(NAME))
        with patch.object(jupyter, "_MAX_BYTES", len(PAYLOAD) - 1):
            with self.assertRaises(jupyter.SessionError):
                self.recover()
        for length in ("-1", "0", "12", "N/A", TOKEN, 2**31 + 1, 10**20, len(PAYLOAD) + 1, len(PAYLOAD) - 1):
            self.http.getresponse.side_effect = [response(length=length)]
            with self.assertRaises(jupyter.SessionError) as error:
                self.recover()
            self.assertNotIn(TOKEN, str(error.exception))
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_recovery_without_length_and_no_overwrite(self):
        self.http.getresponse.side_effect = [response(status=404), response(), response(b"x" * 32)]
        self.assertTrue(self.recover())
        self.assertEqual(self.http.request.call_count, 2)
        with self.assertRaises(jupyter.SessionError):
            self.recover()
        self.assertEqual(self.target.read_bytes(), PAYLOAD)
        self.assertEqual(list(self.folder.iterdir()), [self.target])

    def test_atomic_download_cancellation_and_resume_after_connection_loss(self):
        interrupted = response()
        def read(count):
            if not interrupted.tell():
                self.assertFalse(self.target.exists())
                return BytesIO.read(interrupted, count)
            raise TimeoutError(TOKEN)
        interrupted.read = read
        cancelled = response()
        self.http.getresponse.side_effect = [interrupted, cancelled, response(length=len(PAYLOAD))]
        with self.assertRaises(jupyter.ConnectionLost) as error:
            self.session.download(NAME, self.target, len(PAYLOAD), lambda: False)
        self.assertNotIn(TOKEN, str(error.exception))
        self.assertEqual(list(self.folder.iterdir()), [])
        with self.assertRaises(jupyter.TrackingStopped):
            self.recover(lambda: cancelled.tell() > 0)
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertTrue(self.recover())
        self.assertEqual(self.target.read_bytes(), PAYLOAD)

    def test_target_created_during_download_is_never_replaced(self):
        remote = response()
        def read(count):
            if not remote.tell():
                self.target.write_bytes(b"existing")
            return BytesIO.read(remote, count)
        remote.read = read
        self.http.getresponse.return_value = remote
        with self.assertRaises(jupyter.SessionError):
            self.recover()
        self.assertEqual(self.target.read_bytes(), b"existing")
        self.assertEqual(list(self.folder.iterdir()), [self.target])

    def test_renewed_credentials_only_attach_to_owned_kernel_on_same_server(self):
        self.session._kernel = "/api/kernels/kernel123"
        self.session.gpu = "Tesla T4"
        hint = self.session.detach()
        self.assertNotIn(TOKEN, repr(hint))
        self.assertFalse(self.session._base)
        self.assertFalse(jupyter.Session(URL.replace("/123/", "/456/")).reattach(hint))
        self.http.request.assert_not_called()
        new = jupyter.Session(URL.replace(TOKEN, "new-token-only-for-testing"))
        self.http.getresponse.side_effect = [
            response(status=404), response(b'{"id":"other","execution_state":"idle"}'),
            response(b'{"id":"kernel123","execution_state":"busy"}')]
        self.assertFalse(new.reattach(hint))
        self.assertFalse(new.reattach(hint))
        self.assertTrue(new.reattach(hint))
        self.assertEqual(new.gpu, "Tesla T4")
        self.assertEqual(new._kernel, "/api/kernels/kernel123")
        for call in self.http.request.call_args_list:
            self.assertEqual(call.args[0], "GET")
            self.assertNotIn(TOKEN, call.args[1])
