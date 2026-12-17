"""Preload the exact public weights used by the local integration tests."""
from __future__ import annotations

import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import time
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent


def files_present(kind: str, folder: Path) -> bool:
    """Lightweight status check. Full SHA-256 verification stays in the installer."""
    try:
        entries = json.loads((HERE / f"{kind}-files.json").read_text(encoding="utf-8"))
        return bool(entries) and all(
            (folder / e["file"]).is_file() and (folder / e["file"]).stat().st_size == e["size"]
            for e in entries
        )
    except (OSError, ValueError, KeyError, TypeError):
        return False


def digest(path: Path, entry: dict) -> bool:
    if not path.is_file() or path.stat().st_size != entry["size"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"]


def sources(entry: dict) -> list[str]:
    repo, name = entry["repo"], Path(entry["file"]).name
    if "revision" in entry:
        return [f"https://huggingface.co/{repo}/resolve/{rev}/{name}"
                for rev in (entry["revision"], "main")]
    return [f"https://github.com/facefusion/facefusion-assets/releases/download/{repo}/{name}",
            f"https://huggingface.co/facefusion/{repo}/resolve/main/{name}"]


def download(url: str, temp: Path, size: int):
    offset = temp.stat().st_size if temp.is_file() else 0
    if offset >= size:
        offset = 0
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with urlopen(Request(url, headers=headers), timeout=100) as response:
        if response.status != 206:
            offset = 0
        if offset and not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
            raise OSError("Faylın davamı səhvdir.")
        last = time.monotonic()
        with temp.open("ab" if offset else "wb") as stream:
            while chunk := response.read(1024 * 1024):
                if stream.tell() + len(chunk) > size:
                    raise OSError("Fayl gözləniləndən böyükdür.")
                stream.write(chunk)
                if time.monotonic() - last > 5:
                    print(f"   {100 * stream.tell() // size}% ", flush=True)
                    last = time.monotonic()


def obtain(dest: Path, entry: dict):
    temp = dest.with_suffix(dest.suffix + ".part")
    if dest.is_symlink() or temp.is_symlink():
        raise RuntimeError(f"Fayl keçidini yoxlayın • {dest}")
    if digest(dest, entry):
        return
    # A cancelled process may have finished writing the file just before
    # validation or the final rename. Reuse the verified bytes offline.
    if digest(temp, entry):
        os.replace(temp, dest)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    size = entry["size"]
    partial = temp.stat().st_size if temp.is_file() else 0
    if partial >= size:
        temp.unlink()
        partial = 0
    if shutil.disk_usage(dest.parent).free < size - partial + 100_000_000:
        raise RuntimeError("Model üçün diskdə yer çatmır.")
    for attempt in range(2):
        for url in sources(entry):
            try:
                download(url, temp, size)
            except (OSError, HTTPException):
                continue
            if digest(temp, entry):
                os.replace(temp, dest)
                return
            if temp.stat().st_size >= size:
                temp.unlink()
        if attempt == 0:
            time.sleep(1)
    raise RuntimeError(f"{entry['file']} tam endirilmədi. İnterneti yoxlayıb eyni əmri təkrarlayın.")


def prepare(kind: str, folder: Path):
    entries = json.loads((HERE / f"{kind}-files.json").read_text(encoding="utf-8"))
    if kind == "voice":
        # Do not advertise a broken cache if a repair is interrupted.
        (folder / ".complete").unlink(missing_ok=True)
    for i, entry in enumerate(entries, 1):
        path = folder / entry["file"]
        if not path.resolve().is_relative_to(folder.resolve()):
            raise RuntimeError("Model yolu qovluqdan kənara çıxır.")
        print(f"Model {i}/{len(entries)} • {entry['file']} • {entry['size']/1e6:.1f} MB", flush=True)
        obtain(path, entry)
    if kind == "voice":
        (folder / ".complete").write_text("LocalDoc", encoding="utf-8")
