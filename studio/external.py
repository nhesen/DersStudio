"""Loopback adapter for teachers with an existing VoiceStudio installation."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
import json
import os
from pathlib import Path
import re
import tempfile
import wave

import httpx

from .voice import normalize_text, split_text

_ALIASES = frozenset(
    "alloy ash ballad cedar coral echo fable marin nova onyx sage shimmer verse default".split()
)
_RATE = 24_000  # VoiceStudio v1 PCM contract: S16LE, mono, 24 kHz.
_MAX_AUDIO = 2 * _RATE * 60 * 60 * 2
_CHUNK_LIMIT = 24 * 1024 * 1024
_CANCELLED = "Səsləndirmə dayandırıldı."


def _client() -> httpx.AsyncClient:
    port = os.environ.get("DERS_VS_PORT", "3900")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise RuntimeError("DERS_VS_PORT üçün düzgün port nömrəsi seçin.")
    headers = {"Accept-Encoding": "identity"}
    key = os.environ.get("DERS_VS_KEY", "").strip()
    if key:
        if not re.fullmatch(r"[!-~]+", key):
            raise RuntimeError("DERS_VS_KEY dəyərini yoxlayın.")
        headers["Authorization"] = "Bearer " + key
    return httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{int(port)}/v1/audio/",
        headers=headers, follow_redirects=False, trust_env=False,
        timeout=httpx.Timeout(900, connect=1.5, write=5),
    )


async def _request(client: httpx.AsyncClient, payload: dict | None = None) -> bytes:
    """Bound all replies. Do not send diagnostics or credentials to the UI."""
    speaking = payload is not None
    route = "speech" if speaking else "voices"
    limit = _CHUNK_LIMIT if speaking else 2 * 1024 * 1024
    try:
        async with asyncio.timeout(900 if speaking else 3):
            async with client.stream("POST" if speaking else "GET", route, json=payload) as resp:
                if resp.status_code in (401, 403):
                    raise RuntimeError("VoiceStudio icazə vermədi. DERS_VS_KEY dəyərini yoxlayın.")
                if resp.status_code != 200:
                    raise RuntimeError(f"VoiceStudio sorğunu yerinə yetirmədi (HTTP {resp.status_code}).")
                kind = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                if (kind != ("audio/pcm" if speaking else "application/json")
                        or resp.headers.get("content-encoding", "identity") != "identity"):
                    raise RuntimeError("VoiceStudio gözlənilməyən formatda cavab verdi.")
                result = bytearray()
                async for block in resp.aiter_bytes(chunk_size=64 * 1024):
                    if len(result) + len(block) > limit:
                        raise RuntimeError("VoiceStudio cavabı həddindən artıq böyükdür.")
                    result.extend(block)
                return bytes(result)
    except (TimeoutError, httpx.TimeoutException):
        raise RuntimeError("VoiceStudio vaxtında cavab vermədi. Modelin hazır olduğunu yoxlayın.") from None
    except httpx.HTTPError:
        raise RuntimeError("VoiceStudio ilə əlaqə qurulmadı. Proqramı açın və portu yoxlayın.") from None


async def _profiles(client: httpx.AsyncClient) -> list[dict]:
    try:
        listing = json.loads(await _request(client))
    except (ValueError, RecursionError):
        listing = None
    if not isinstance(listing, dict) or not isinstance(listing.get("voices"), list):
        raise RuntimeError("VoiceStudio səs siyahısını oxumaq mümkün olmadı.")
    # The same endpoint lists built-in aliases. Only actual profile IDs
    # are safe to address. Names are non-unique and may select a preset.
    profiles = {}
    for row in listing["voices"]:
        if not isinstance(row, dict) or row.get("type") != "profile":
            continue
        vid = row.get("voice_id", row.get("id"))
        name = row.get("name")
        if (isinstance(vid, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", vid)
                and vid.lower() not in _ALIASES and isinstance(name, str) and name.strip()):
            profiles[vid] = {"id": vid, "name": name.strip()[:160]}
    return list(profiles.values())


def voices() -> list[dict]:
    """List saved profiles only. Run in a synchronous worker thread."""
    async def fetch():
        async with _client() as client:
            return await _profiles(client)
    return asyncio.run(fetch())


def synthesize(*, voice_id: str, text: str, speed: float, output: Path,
               progress: Callable[[float, str], None], cancelled: Callable[[], bool]) -> None:
    """Never publish an incomplete lesson on error or cancellation."""
    if not 0.5 <= speed <= 2:
        raise RuntimeError("Sürət 0,5 ilə 2 arasında olmalıdır.")
    chunks = split_text(normalize_text(text), limit=900)
    if not chunks or not voice_id:
        raise RuntimeError("VoiceStudio profilini seçin və mətni daxil edin.")

    async def generate(temp: Path):
        async with _client() as client:
            if not any(row["id"] == voice_id for row in await _profiles(client)):
                raise RuntimeError("Saxlanmış səs profili tapılmadı. Siyahını yeniləyin.")
            with wave.open(str(temp), "wb") as audio:
                audio.setparams((1, 2, _RATE, 0, "NONE", ""))
                gap = bytes(int(_RATE * 0.16) * 2)
                for i, chunk in enumerate(chunks):
                    progress(i / len(chunks), f"VoiceStudio mətni səsləndirir ({i + 1}/{len(chunks)})")
                    raw = await _request(client, {
                        "model": "omnivoice", "voice": voice_id, "input": chunk,
                        "language": "az", "speed": speed, "response_format": "pcm",
                    })
                    if not raw or len(raw) % 2:
                        raise RuntimeError("VoiceStudio natamam səs göndərdi.")
                    if not any(raw):
                        raise RuntimeError("VoiceStudio səssiz audio göndərdi. Səs profilini yoxlayın.")
                    if audio.tell() * 2 + len(raw) + (len(gap) if i else 0) > _MAX_AUDIO:
                        raise RuntimeError("Səs iki saatı keçir. Mətni bir neçə dərsə bölün.")
                    if i:
                        audio.writeframesraw(gap)
                    audio.writeframesraw(raw)

    async def monitor(temp: Path):
        # A slow CPU render can take minutes before the first byte arrives.
        job = asyncio.create_task(generate(temp))
        try:
            while not job.done():
                if cancelled():
                    raise RuntimeError(_CANCELLED)
                await asyncio.wait({job}, timeout=0.2)
            await job
        finally:
            if not job.done():
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)

    try:
        with tempfile.TemporaryDirectory(dir=output.parent) as staging:
            temp = Path(staging) / "lesson.wav"
            asyncio.run(monitor(temp))
            if cancelled():
                raise RuntimeError(_CANCELLED)
            temp.replace(output)
    except (OSError, wave.Error):
        raise RuntimeError("Səs faylını saxlamaq mümkün olmadı. Boş disk sahəsini yoxlayın.") from None
    progress(1.0, "VoiceStudio səsləndirməsi hazırdır.")
