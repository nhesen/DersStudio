"""Azerbaijani narration. Model imports and all biometric processing stay in a child."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable
import unicodedata
import wave

from scripts.weights import files_present

_LOCALDOC = Path(__file__).resolve().parents[1] / ".tools" / "localdoc"
_PACKAGES = ("omnivoice", "torch", "torchaudio", "transformers", "soundfile", "safetensors")
_ONES = "sıfır bir iki üç dörd beş altı yeddi səkkiz doqquz".split()
_TENS = "sıfır on iyirmi otuz qırx əlli altmış yetmiş səksən doxsan".split()
_SCALES = ("", "min", "milyon", "milyard", "trilyon", "kvadrilyon")
_UNITS = {
    "%": "faiz", "₼": "manat", "AZN": "manat", "°C": "dərəcə Selsi",
    "mm": "millimetr", "sm": "santimetr", "cm": "santimetr", "m": "metr", "km": "kilometr",
    "kq": "kiloqram", "kg": "kiloqram", "ml": "millilitr", "l": "litr",
    "Hz": "hers", "kHz": "kilohers", "MHz": "meqahers",
    "m/s": "metr", "km/saat": "kilometr",
}
_UNIT_PATTERN = "|".join(map(re.escape, sorted(_UNITS, key=len, reverse=True)))
_NUMBER = re.compile(
    r"(?<!\w)([-−]?)([0-9]+)(?:[,.]([0-9]+))?"
    rf"(?:(-c[ıiuü])|[ \t]*({_UNIT_PATTERN})(?![/^]))?"
    r"(?:-(d[aə]n?|d[ıiuü]r|[yl]?[aə]|n?[ıiuü]n?|l[aə]r|l[ıiuü][kq]))?(?!\w)"
)
_INSTALL_ERROR = "Səs modulu hazır deyil. requirements-voice.txt paketlərini quraşdırın."
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class VoiceMemoryError(RuntimeError):
    """The GPU voice job ran out of memory and can be retried on the CPU."""


def _integer(digits: str) -> str:
    if len(digits) > len(_SCALES) * 3 or (digits.startswith("0") and len(digits) > 1):
        return " ".join(_ONES[int(d)] for d in digits)
    n = int(digits)
    words = []
    for i in reversed(range(len(_SCALES))):
        group = n // (1000**i) % 1000
        if not group:
            continue
        h, rem = divmod(group, 100)
        if h > 1:
            words.append(_ONES[h])
        if h:
            words.append("yüz")
        tens, units = divmod(rem, 10)
        if tens:
            words.append(_TENS[tens])
        if units and not (group == 1 and i == 1):
            words.append(_ONES[units])
        if i:
            words.append(_SCALES[i])
    return " ".join(words) or _ONES[0]


def _number(match: re.Match) -> str:
    sign, whole, fraction, ordinal, unit, ending = match.groups()
    spoken = _integer(whole)
    if fraction:
        if len(fraction) <= 3:
            scale = ("onda", "yüzdə", "mində")[len(fraction) - 1]
            spoken += " tam " + scale + " " + _integer(fraction.lstrip("0") or "0")
        else:
            spoken += " vergül " + " ".join(_ONES[int(c)] for c in fraction)
    if ordinal:
        harmony = {"a": "ı", "ı": "ı", "e": "i", "ə": "i", "i": "i",
                   "ö": "ü", "ü": "ü", "o": "u", "u": "u"}
        v = next(harmony[c] for c in reversed(spoken) if c in harmony)
        spoken += ("" if spoken[-1] in harmony else v) + "nc" + v
    spoken = ("mənfi " if sign else "") + spoken
    if unit:
        prefix = {"m/s": "saniyədə ", "km/saat": "saatda "}.get(unit, "")
        spoken = prefix + spoken + " " + _UNITS[unit]
    return spoken + (ending or "")


def normalize_text(text: str) -> str:
    """Conservative normalization. Dates, formulas and ambiguous units should be spelled out."""
    text = unicodedata.normalize("NFC", text).replace("\u00a0", " ")
    text = re.sub(r"(?<=[0-9])[ \t]*(?=[a-zA-ZəƏüÜçÇğĞöÖşŞıİ])", " ", text)
    text = _NUMBER.sub(_number, text)
    return text.strip()


def split_text(text: str, limit: int = 280) -> list[str]:
    """Prefer paragraphs, then sentence and clause breaks; never drop a long token."""
    if limit < 1:
        raise ValueError("limit must be positive")
    parts = []
    for paragraph in text.splitlines():
        rest = " ".join(paragraph.split())
        while len(rest) > limit:
            window = rest[:limit + 1]
            end = 0
            for pattern in (r'[.!?…][»”"]? ', r"[,;:] ", " "):
                for m in re.finditer(pattern, window):
                    end = m.end() - 1
                if end >= limit // 3:
                    break
            end = end or limit
            parts.append(rest[:end])
            rest = rest[end:].lstrip()
        if rest:
            parts.append(rest)
    return parts


def _python() -> str:
    return os.environ.get("DERS_VOICE_PYTHON") or sys.executable


def localdoc_incomplete() -> bool:
    # A fresh manual installation can still use the first-run Hugging Face
    # download. Do not start a second download after an interrupted setup.
    return (not os.environ.get("DERS_LOCALDOC_MODEL") and _LOCALDOC.exists()
            and (not (_LOCALDOC / ".complete").is_file() or not files_present("voice", _LOCALDOC)))


def voice_installed() -> bool:
    """Lightweight dependency check. Model weights download on first use."""
    if _python() == sys.executable:
        return all(importlib.util.find_spec(p) is not None for p in _PACKAGES)
    try:
        probe = ("import importlib.util as i,sys;"
                 "sys.exit(not all(i.find_spec(p) for p in sys.argv[1:]))")
        return subprocess.run([_python(), "-c", probe, *_PACKAGES],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=_NO_WINDOW, timeout=6).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _run_worker(payload: dict, progress: Callable, cancelled: Callable) -> None:
    """Use pipes so private text never appears in a process list or temporary JSON."""
    cmd = [_python(), "-X", "utf8", "-u", str(Path(__file__).with_name("voice_worker.py"))]
    try:
        worker = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    except OSError:
        raise RuntimeError(_INSTALL_ERROR) from None
    messages = queue.SimpleQueue()

    def send_job():
        # Long scripts can exceed the pipe buffer before the worker starts reading.
        try:
            with worker.stdin as stream:
                stream.write(json.dumps(payload).encode())
        except OSError:
            pass  # The worker exited or was cancelled.

    def read_events():
        try:
            for line in worker.stdout:
                if line.startswith(b"DERS:"):
                    event = json.loads(line[5:])
                    if not isinstance(event, dict):
                        raise ValueError()
                    messages.put(event)
        except (ValueError, RecursionError):
            messages.put({"error": "Səs modulunun cavabı oxunmadı."})
        finally:
            messages.put(None)

    reader = threading.Thread(target=read_events, daemon=True)
    writer = threading.Thread(target=send_job, daemon=True)
    reader.start()
    writer.start()
    try:
        stage, fraction = "Səs modulu başladılır", 0.0
        started = last_update = time.monotonic()
        eof = False
        while not eof or worker.poll() is None:
            if cancelled():
                raise RuntimeError("Səsləndirmə dayandırıldı.")
            try:
                event = messages.get(timeout=0.15)
            except queue.Empty:
                now = time.monotonic()
                if fraction < 1 and now - last_update > 10:
                    progress(fraction, f"{stage} · {int(now - started)} san.")
                    last_update = now
                continue
            if event is None:
                eof = True
                continue
            if "error" in event:
                if event.get("code") == "cuda_oom":
                    raise VoiceMemoryError(event["error"])
                raise RuntimeError(event["error"])
            stage, fraction = event.get("message"), event.get("fraction")
            if (not isinstance(stage, str) or not isinstance(fraction, (float, int))
                    or not 0 <= fraction <= 1):
                raise RuntimeError("Səs modulunun cavabı oxunmadı.")
            progress(fraction, stage)
            last_update = time.monotonic()
        if worker.wait() or fraction != 1:
            raise RuntimeError("Səs prosesi dayandı. Yaddaşı və səs modulunun quraşdırılmasını yoxlayın.")
    finally:
        if worker.poll() is None:
            worker.terminate()
            try:
                worker.wait(timeout=3)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()
        reader.join(timeout=2)
        writer.join(timeout=2)
        worker.stdout.close()


def synthesize(*, engine: str, reference: Path, transcript: str, text: str, speed: float,
               output: Path, progress: Callable[[float, str], None],
               cancelled: Callable[[], bool]) -> None:
    """Generate mono PCM WAV, committing the file only on successful completion."""
    if engine not in ("localdoc", "omnivoice"):
        raise RuntimeError("Naməlum səs modeli.")
    if not reference.is_file() or not transcript.strip():
        raise RuntimeError("Səs nümunəsi və onun dəqiq mətni lazımdır.")
    if not 0.5 <= speed <= 2:
        raise RuntimeError("Sürət 0,5 ilə 2 arasında olmalıdır.")
    if cancelled():
        raise RuntimeError("Səsləndirmə dayandırıldı.")
    # Slower speech produces more audio tokens for the same number of characters.
    limit = int(120 * min(speed, 1)) if os.environ.get("DERS_LOW_VRAM") == "1" else 280
    chunks = split_text(normalize_text(text), limit)
    if not chunks:
        raise RuntimeError("Səsləndiriləcək mətni daxil edin.")
    if not voice_installed():
        raise RuntimeError(_INSTALL_ERROR)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        temp = Path(staging) / "audio.wav"
        payload = dict(engine=engine, reference=str(reference.resolve()), transcript=transcript.strip(),
                       chunks=chunks, speed=speed, output=str(temp.resolve()))
        _run_worker(payload, progress, cancelled)
        if cancelled():
            raise RuntimeError("Səsləndirmə dayandırıldı.")
        try:
            with wave.open(str(temp), "rb") as audio:
                if audio.getnframes() <= 0 or audio.getnchannels() != 1 or audio.getsampwidth() != 2:
                    raise wave.Error()
                # A valid header alone does not guarantee that the final chunk was written.
                audio.setpos(audio.getnframes() - 1)
                if len(audio.readframes(1)) != 2:
                    raise wave.Error()
        except (OSError, EOFError, wave.Error):
            raise RuntimeError("Səs modeli etibarlı WAV faylı yaratmadı.") from None
        temp.replace(output)
