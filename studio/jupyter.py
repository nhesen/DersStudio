"""Bounded, user-initiated Jupyter requests to a single Kaggle GPU session.

The VS Code URL is a credential. Don't persist it, expose raw exceptions, follow
redirects or accept arbitrary HTTP/WS destinations. Only use a kernel we create.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import http.client
import json
import logging
import re
import time
import uuid

from websockets.sync.client import connect as ws_connect

HOST = "kkb-production.jupyter-proxy.kaggle.net"
_ENDPOINT = re.compile(r"https://" + re.escape(HOST) +
                       r"(/k/[a-zA-Z0-9_-]{1,128}/[A-Za-z0-9_-][A-Za-z0-9_.-]{15,8191}/proxy)/?")
_RESULT = re.compile(r"DersStudio_[0-9a-f]{32}\.(mp4|wav)")
# Websocket debug output can otherwise include both the URL and notebook source.
_QUIET = logging.Logger("dersstudio.private", level=logging.CRITICAL + 1)
_QUIET.propagate = False
_QUIET.addHandler(logging.NullHandler())
_LOST = ("Canlı bağlantı kəsildi. Kaggle-da sessiyanı və Output bölməsini yoxlayın. "
         "İş davam edə bilər. Yenidən qoşulmaq üçün cari VSCode Compatible URL-i istifadə edin.")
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
        if state in ("dead", "restarting"):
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

    def download(self, name, target, size, stopped):
        if not _RESULT.fullmatch(name) or not 12 < size <= 2 * 1024**3:
            raise SessionError("Nəticənin adı və ya ölçüsü düzgün deyil.")
        # Jupyter's contents root can be /kaggle/working, /kaggle, or /.
        for root in ("", "working/", "kaggle/working/"):
            with self._http("GET", "/files/" + root + name) as response:
                if response.status == 404:
                    continue
                if response.status != 200:
                    raise ConnectionLost(_LOST)
                count = 0
                with target.open("xb") as out:
                    while True:
                        if stopped():
                            raise TrackingStopped()
                        chunk = response.read(1024 * 512)
                        if not chunk:
                            break
                        count += len(chunk)
                        if count > size:
                            break
                        out.write(chunk)
                if count != size:
                    raise SessionError("Endirilmiş faylın ölçüsü düzgün deyil. Kaggle-da Output bölməsini yoxlayın.")
                return
        raise SessionError("Hazır fayl endirilmədi. Kaggle-da Output bölməsini yoxlayın.")
