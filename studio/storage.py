"""Private single-user storage. Clients only address records by generated IDs."""
import json
import os
import re
import shutil
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from threading import Event, RLock

from fastapi import HTTPException

from .media import PICTURE, VIDEO

_ASSETS = {
    "video": {"clip" + ext for ext in VIDEO},
    "portrait": {"portrait" + ext for ext in PICTURE},
    "reference": {"ref.wav"},
}


def home():
    if "DERS_HOME" in os.environ:
        return Path(os.environ["DERS_HOME"]).expanduser().resolve()
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DersStudio"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "DersStudio"
    return Path.home() / ".local" / "share" / "DersStudio"


def write(folder, obj):
    temp = folder / "meta.tmp"
    temp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    temp.replace(folder / "meta.json")


def safe(root, record):
    if not re.fullmatch("[0-9a-f]{32}", record):
        raise HTTPException(404, "Qeyd tapılmadı.")
    folder = root / record
    meta = folder / "meta.json"
    if not meta.is_file() or folder.resolve() != folder or meta.is_symlink():
        raise HTTPException(404, "Qeyd tapılmadı.")
    return folder


def read(folder):
    try:
        item = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        if (not isinstance(item, dict) or item.get("id") != folder.name
                or type(item.get("created")) is not int or not isinstance(item.get("name", ""), str)):
            raise ValueError
        if folder.parent.name == "jobs":
            if (item.get("status") not in ("running", "stopped", "error", "done")
                    or item.get("format") not in ("mp4", "mp3", "wav")
                    or type(item.get("progress", 0)) is not int):
                raise ValueError
            item.setdefault("name", "Adsız dərs")
            if item["status"] == "done":
                path = folder / ("output." + item["format"])
                if (not path.is_file() or path.is_symlink() or path.stat().st_size != item.get("size")):
                    # Re-check on every read so restoring the file also restores
                    # the result. Do not rewrite the original metadata.
                    item.update(status="error", message="Nəticə faylı tapılmadı və ya natamamdır.")
        elif (not item.get("name") or item.get("consent") is not True or
              (item.get("reference") and not isinstance(item.get("transcript"), str))):
            raise ValueError
        return item
    except (OSError, ValueError, RecursionError) as exc:
        raise HTTPException(409, "Qeydin məlumatı zədələnib.") from exc


def asset_path(folder, profile, key):
    value = profile.get(key)
    if not isinstance(value, str) or value not in _ASSETS.get(key, ()):
        raise HTTPException(404, "Profil faylı tapılmadı.")
    path = folder / value
    if not path.is_file() or path.is_symlink():
        raise HTTPException(404, "Profil faylı tapılmadı.")
    return path


def output_path(folder, job):
    if job["status"] != "done" or job["format"] not in ("mp4", "wav", "mp3"):
        raise HTTPException(404, "Fayl hazır deyil.")
    path = folder / ("output." + job["format"])
    if not path.is_file() or path.is_symlink():
        raise HTTPException(404, "Fayl tapılmadı.")
    return path


def records(root):
    items = []
    for path in root.glob("*/meta.json"):
        try:
            items.append(read(safe(root, path.parent.name)))
        except (OSError, HTTPException):
            continue
    return sorted(items, key=lambda v: v["created"], reverse=True)


def allocate(root):
    key = uuid.uuid4().hex
    directory = root / key
    directory.mkdir(mode=0o700)
    return directory, {"id": key, "created": int(time.time() * 1000)}


class Store:
    def __init__(self, root):
        root = root.resolve()
        self.profiles, self.jobs = root / "profiles", root / "jobs"
        self.lock = RLock()
        self.stop = Event()
        self.active = None
        self.audio_source = None
        self.thread = None
        self.live = None
        self.live_hint = None
        self.connecting = False
        for parent in (self.profiles, self.jobs):
            parent.mkdir(mode=0o700, parents=True, exist_ok=True)

    @contextmanager
    def session(self):
        # Keep the lock file in place. Closing its handle releases the OS lock,
        # including after a crash. Recover work only once ownership is certain.
        with (self.jobs.parent / ".studio.lock").open("a+b") as lock:
            try:
                if os.name == "nt":
                    import msvcrt
                    if not lock.tell():
                        lock.write(b"0")
                        lock.flush()
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError("Bu qovluq başqa DərsStudio pəncərəsində açıqdır. "
                                   "Əvvəlki proqramı bağlayın və ya başqa DERS_HOME seçin.") from exc
            for job in records(self.jobs):
                if job["status"] == "running":
                    directory = safe(self.jobs, job["id"])
                    message = ("İzləmə kəsilib. Kaggle-da yoxlayın və ya izləməni bərpa edin."
                               if job.get("remote") else "Proqram iş tamamlanmadan bağlanıb.")
                    if job.get("engine") == "kaggle_live":
                        message = "Eyni Kaggle sessiyasına qoşulub “Nəticəni yoxla” seçin. İş davam edə bilər."
                    job.update(status="stopped", message=message)
                    write(directory, job)
                    shutil.rmtree(directory / "work", ignore_errors=True)
            try:
                yield
            finally:
                self.stop.set()
                if self.thread and self.thread.is_alive():
                    self.thread.join()
                self.live = None
                self.live_hint = None
