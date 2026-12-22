"""Bounded, user-initiated Jupyter requests to a single Kaggle GPU session.

The VS Code URL is a credential. Don't persist it, expose raw exceptions, follow
redirects or accept arbitrary HTTP/WS destinations. Only use a kernel we create.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import http.client
import json
import logging
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time
import uuid

from websockets.sync.client import connect as ws_connect

HOST = "kkb-production.jupyter-proxy.kaggle.net"
_ENDPOINT = re.compile(r"https://" + re.escape(HOST) +
                       r"(/k/[a-zA-Z0-9_-]{1,128}/[A-Za-z0-9_-][A-Za-z0-9_.-]{15,8191}/proxy)/?")
_RESULT = re.compile(r"DersStudio_[0-9a-f]{32}\.(mp4|wav)")
_MAX_BYTES = 2 * 1024**3
_BAD_SIZE = "Nəticənin adı və ya ölçüsü düzgün deyil."
_INCOMPLETE = "Endirilmiş faylın ölçüsü düzgün deyil. Kaggle-da Output bölməsini yoxlayın."
# Websocket debug output can otherwise include both the URL and notebook source.
_QUIET = logging.Logger("dersstudio.private", level=logging.CRITICAL + 1)
_QUIET.propagate = False
_QUIET.addHandler(logging.NullHandler())
_LOST = ("Canlı bağlantı kəsildi. Eyni Kaggle sessiyasının cari VSCode Compatible URL-i ilə "
         "yenidən qoşulub Nəticələr → Nəticəni yoxla seçin. İş təkrar göndərilmədi.")
_GPU = """
import subprocess, shutil
_gpus = []
if shutil.which("nvidia-smi"):
    _info = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=15)
    if _info.returncode == 0:
        _gpus = _info.stdout.strip().splitlines()
print("DERS:gpu:" + (_gpus[0].strip() if _gpus else ""), flush=True)
"""


class InvalidSession(ValueError):
    """Expected input or GPU error, with a fixed user-facing description."""


class SessionError(RuntimeError):
    """An error that doesn't require reconnecting."""


class ConnectionLost(RuntimeError):
    """Safe text for this client. No application retry of an uncertain request."""


class TrackingStopped(Exception):
    pass


class Session:
    def __init__(self, url):
        match = _ENDPOINT.fullmatch(url.strip())
        if not match:
            raise InvalidSession("Kaggle-da Run → Kaggle Jupyter Server → VSCode Compatible URL ünvanını köçürün.")
        self._base = match[1]
        self._kernel = None
        self.gpu = ""

    @contextmanager
    def _http(self, method, route, body=None):
        # Direct TLS with cert/hostname verification. No automatic redirects or logs.
        conn = http.client.HTTPSConnection(HOST, timeout=25)
        try:
            conn.request(method, self._base + route, body=body,
                         headers={"Content-Type": "application/json"} if body else {})
            response = conn.getresponse()
            if response.status not in (200, 201, 204, 404):
                raise ConnectionLost(_LOST)
            yield response
        except (http.client.HTTPException, OSError, ValueError):
            raise ConnectionLost(_LOST) from None
        finally:
            conn.close()

    def open(self):
        with self._http("POST", "/api/kernels", b'{"name":"python3"}') as response:
            if response.status not in (200, 201):
                raise ConnectionLost(_LOST)
            kernel = json.loads(response.read(65536)).get("id")
            if not isinstance(kernel, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", kernel):
                raise ConnectionLost(_LOST)
        self._kernel = "/api/kernels/" + kernel

        def detect(line):
            match = re.fullmatch(r"DERS:gpu:([A-Za-z0-9 .()/+-]{1,80})", line)
            if match:
                self.gpu = match[1].strip()
        try:
            self.execute(_GPU, detect, lambda: False, timeout=60)
            if not self.gpu:
                raise InvalidSession("GPU tapılmadı. Settings → Accelerator → GPU T4 x2 seçin və yenidən qoşulun.")
        except Exception:
            self.close()
            raise
        return self.gpu

    def detach(self):
        """Remember only our own kernel and server ID in RAM, never a URL or token."""
        hint = (self._base.split("/")[2], self._kernel, self.gpu) if self._kernel and self._base else None
        self._base, self._kernel, self.gpu = "", None, ""
        return hint

    def reattach(self, hint):
        """A refreshed proxy URL may still have the exact kernel with a warm model cache."""
        if not hint or self._kernel:
            return False
        server, kernel, gpu = hint
        if (server != self._base.split("/")[2] or not gpu
                or not re.fullmatch(r"/api/kernels/[a-zA-Z0-9_-]{1,128}", kernel)):
            return False
        with self._http("GET", kernel) as response:
            if response.status == 404:
                return False
            if response.status != 200:
                raise ConnectionLost(_LOST)
            info = json.loads(response.read(65536))
        if info.get("id") != kernel.rsplit("/", 1)[1] or info.get("execution_state") not in {"busy", "idle"}:
            return False
        self._kernel, self.gpu = kernel, gpu
        return True

    def close(self):
        # Never stop another editor's kernel or the user's entire Kaggle session.
        if self._kernel:
            path, self._kernel = self._kernel, None
            try:
                with self._http("DELETE", path):
                    pass
            except ConnectionLost:
                pass
        self._base = ""
        self.gpu = ""

    def check_idle(self):
        with self._http("GET", self._kernel) as response:
            if response.status != 200:
                raise ConnectionLost(_LOST)
            state = json.loads(response.read(65536)).get("execution_state")
        if state == "busy":
            raise SessionError("Əvvəlki emal davam edir. Bitməsini gözləyin.")
        if state != "idle":
            raise ConnectionLost(_LOST)

    def execute(self, code, on_line, stopped, timeout=7200):
        """Wait for the matching shell reply *and* IOPub idle, ignoring unrelated traffic."""
        if not self._kernel:
            raise ConnectionLost(_LOST)
        msg_id, session = uuid.uuid4().hex, uuid.uuid4().hex
        message = {
            "channel": "shell",
            "header": {"msg_id": msg_id, "session": session, "msg_type": "execute_request",
                       "username": "DersStudio", "version": "5.3", "date": datetime.now(timezone.utc).isoformat()},
            "parent_header": {}, "metadata": {}, "buffers": [],
            "content": {"code": code, "silent": False, "store_history": False, "user_expressions": {},
                        "allow_stdin": False, "stop_on_error": True},
        }
        uri = f"wss://{HOST}{self._base}{self._kernel}/channels?session_id={session}"
        reply = idle = False
        pending = ""
        end = time.monotonic() + timeout
        try:
            with ws_connect(uri, proxy=None, open_timeout=25, close_timeout=2, max_size=4 * 1024**2,
                            logger=_QUIET, ping_interval=25, ping_timeout=45) as socket:
                if stopped():
                    raise TrackingStopped()
                socket.send(json.dumps(message))
                while not (reply and idle):
                    if stopped():
                        raise TrackingStopped()
                    if time.monotonic() > end:
                        raise ConnectionLost(_LOST)
                    try:
                        data = socket.recv(timeout=1)
                    except TimeoutError:
                        continue
                    if not isinstance(data, str):
                        continue  # Binary rich display buffers aren't used by our code.
                    packet = json.loads(data)
                    if packet.get("parent_header", {}).get("msg_id") != msg_id:
                        continue
                    kind = packet.get("msg_type") or packet["header"]["msg_type"]
                    content = packet["content"]
                    if kind == "execute_reply":
                        if content.get("status") != "ok":
                            raise ConnectionLost("Kaggle kodu icra edə bilmədi. Sessiyanı və interneti yoxlayın.")
                        reply = True
                    elif kind == "status" and content.get("execution_state") == "idle":
                        idle = True
                    elif kind == "stream" and content.get("name") == "stdout":
                        lines = (pending + content["text"]).split("\n")
                        pending = lines.pop()[-1024:]
                        for line in lines:
                            on_line(line.rstrip("\r"))
                if pending:
                    on_line(pending)
        except (TrackingStopped, ConnectionLost):
            raise
        except Exception:
            raise ConnectionLost(_LOST) from None

    @contextmanager
    def _result(self, name, stopped):
        """Look up only the expected lesson. No code execution or directory scans."""
        if not isinstance(name, str) or not _RESULT.fullmatch(name):
            raise SessionError(_BAD_SIZE)
        # Jupyter's contents root can be /kaggle/working, /kaggle, or /.
        for root in ("", "working/", "kaggle/working/"):
            if stopped():
                raise TrackingStopped()
            with self._http("GET", "/files/" + root + name) as response:
                if response.status == 404:
                    continue
                if response.status != 200:
                    raise ConnectionLost(_LOST)
                raw = (response.getheader("Content-Length") if hasattr(response, "getheader")
                       else getattr(response, "headers", {}).get("Content-Length"))
                size = None
                if raw is not None:
                    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,10}", raw):
                        raise SessionError(_BAD_SIZE)
                    size = int(raw)
                    if not 12 < size <= _MAX_BYTES:
                        raise SessionError(_BAD_SIZE)
                yield response, size
                return
        yield None, None

    def result_size(self, name) -> int | None:
        """None means the result is absent or the server did not advertise its size."""
        with self._result(name, lambda: False) as (_, size):
            return size

    def recover_file(self, name, target, stopped) -> bool:
        """Read an existing result, including chunked responses. False means missing."""
        return self._download(name, target, None, stopped)

    def download(self, name, target, size, stopped):
        if type(size) is not int or not 12 < size <= _MAX_BYTES:
            raise SessionError(_BAD_SIZE)
        if not self._download(name, target, size, stopped):
            raise SessionError("Hazır fayl endirilmədi. Kaggle-da Output bölməsini yoxlayın.")

    def _download(self, name, target, expected, stopped):
        with self._result(name, stopped) as (response, size):
            if response is None:
                return False
            if expected is not None and size is not None and size != expected:
                raise SessionError(_INCOMPLETE)
            expected = expected or size
            if target.exists() or target.is_symlink():
                raise SessionError("Nəticə faylı artıq mövcuddur.")
            part = None
            try:
                with NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as out:
                    part = Path(out.name)
                    count = 0
                    limit = expected or _MAX_BYTES
                    while True:
                        if stopped():
                            raise TrackingStopped()
                        try:
                            chunk = response.read(min(512 * 1024, limit - count + 1))
                        except (http.client.HTTPException, OSError):
                            raise ConnectionLost(_LOST) from None
                        if not chunk:
                            break
                        count += len(chunk)
                        if count > limit:
                            raise SessionError(_INCOMPLETE)
                        out.write(chunk)
                if count <= 12 or (expected is not None and count != expected):
                    raise SessionError(_INCOMPLETE)
                if stopped():
                    raise TrackingStopped()
                # Publish only the complete file. Neither operation replaces a
                # target another process may have created during the download.
                if os.name == "nt":
                    part.rename(target)
                else:
                    os.link(part, target)
                return True
            except FileExistsError:
                raise SessionError("Nəticə faylı artıq mövcuddur.") from None
            except OSError:
                raise SessionError("Nəticə saxlanılmadı. Kompüterdə boş yer və yazma icazəsini yoxlayın.") from None
            finally:
                if part is not None:
                    part.unlink(missing_ok=True)
