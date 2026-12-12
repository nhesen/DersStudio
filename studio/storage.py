"""Private single-user storage. Clients only address records by generated IDs."""
import json
import os
import re
import shutil
import sys
import time
import uuid
from pathlib import Path
from threading import Event, RLock

from fastapi import HTTPException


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
    if not (folder / "meta.json").is_file() or folder.is_symlink():
        raise HTTPException(404, "Qeyd tapılmadı.")
    return folder


def read(folder):
    return json.loads((folder / "meta.json").read_text(encoding="utf-8"))


def records(root):
    items = []
    for path in root.glob("*/meta.json"):
        if not re.fullmatch("[0-9a-f]{32}", path.parent.name) or path.parent.is_symlink():
            continue
        try:
            items.append(read(path.parent))
        except (OSError, ValueError):
            continue
    return sorted(items, key=lambda v: v["created"], reverse=True)


def allocate(root):
    key = uuid.uuid4().hex
    directory = root / key
    directory.mkdir(mode=0o700)
    return directory, {"id": key, "created": int(time.time() * 1000)}


class Store:
    def __init__(self, root):
        self.profiles, self.jobs = root / "profiles", root / "jobs"
        self.lock = RLock()
        self.stop = Event()
        self.active = None
        self.thread = None
        for parent in (self.profiles, self.jobs):
            parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        for job in records(self.jobs):
            if job["status"] == "running":
                directory = safe(self.jobs, job["id"])
                job.update(status="stopped", message="Proqram iş tamamlanmadan bağlanıb.")
                write(directory, job)
                shutil.rmtree(directory / "work", ignore_errors=True)
