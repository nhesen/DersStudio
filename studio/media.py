"""Validate input and normalise classroom media with FFmpeg."""
import subprocess
import time
import wave
import json
import math
import sys
from array import array
from pathlib import Path

MiB = 1024**2
PICTURE = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".avi"}
AUDIO = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac"}
INPUT = ["-protocol_whitelist", "file", "-format_whitelist",
         "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,wav,mp3,flac,ogg,aac,image2,image2pipe,png_pipe,jpeg_pipe,webp_pipe"]


def run_ff(args, cancelled=None, timeout=300):
    try:
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as process:
            start = time.monotonic()
            while True:
                try:
                    data, _ = process.communicate(timeout=.3)
                    break
                except subprocess.TimeoutExpired:
                    if (cancelled and cancelled()) or time.monotonic() - start > timeout:
                        process.kill()
                        process.wait()
                        raise RuntimeError("Media emalı dayandırıldı və ya vaxt bitdi.")
            if process.returncode:
                raise RuntimeError("Fayl oxunmadı. Formatı və səs kanalını yoxlayın.")
            return data
    except FileNotFoundError:
        raise RuntimeError("FFmpeg və ffprobe tapılmadı. Quraşdırmanı tamamlayın.") from None


def probe(path):
    data = json.loads(run_ff(["ffprobe", "-v", "error", *INPUT, "-show_entries",
                      "stream=codec_type,width,height:stream_disposition=attached_pic:format=duration,format_name",
                      "-of", "json", str(path)], timeout=30))
    streams = data.get("streams", [])
    info = data.get("format", {})
    try:
        duration = float(info.get("duration", 0))
    except (ValueError, TypeError):
        raise RuntimeError("Fayl müddəti oxunmadı.") from None
    if not math.isfinite(duration) or duration > 7201:
        raise RuntimeError("Ən çoxu iki saatlıq fayl seçin.")
    for stream in streams:
        if stream.get("width", 0) * stream.get("height", 0) > 26_000_000:
            raise RuntimeError("Görüntünün ölçüsünü 26 meqapikseldən aşağı salın.")
    if Path(path).suffix.lower() in PICTURE and info.get("format_name") not in {
        "image2", "image2pipe", "png_pipe", "jpeg_pipe", "webp_pipe"
    }:
        raise RuntimeError("Portret və ya fon üçün işlək şəkil seçin.")
    return {s.get("codec_type") for s in streams if not s.get("disposition", {}).get("attached_pic")}, duration


def upload(file, directory, stem, kinds, limit):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in kinds:
        raise RuntimeError("Uyğun formatlar " + ", ".join(sorted(kinds)))
    dest = directory / (stem + suffix)
    with dest.open("xb") as out:
        size = 0
        while block := file.file.read(MiB):
            size += len(block)
            if size > limit * MiB:
                raise RuntimeError(f"Bu fayl üçün hədd {limit} MB-dır.")
            out.write(block)
    if not size:
        raise RuntimeError("Fayl boşdur.")
    streams, duration = probe(dest)
    if kinds <= VIDEO | PICTURE:
        if "video" not in streams or (suffix in VIDEO and duration <= 0 and suffix != ".webm"):
            raise RuntimeError("Aydın şəkil və ya işlək video seçin.")
    elif "audio" not in streams:
        raise RuntimeError("Faylda səs yoxdur.")
    return dest


def wav(source, dest, *, reference=False, cancelled=None):
    run_ff(["ffmpeg", "-nostdin", "-v", "error", "-y", *INPUT, "-i", str(source),
            "-t", "16" if reference else "7201", "-map", "0:a:0", "-vn", "-map_metadata", "-1",
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(dest)], cancelled)
    with wave.open(str(dest), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()
        if reference:
            if not 3 <= duration <= 15.15:
                raise RuntimeError("Nümunə 3-15 saniyə olmalıdır. 8-10 saniyə tövsiyə edirik.")
            samples = array("h", audio.readframes(audio.getnframes()))
            if sys.byteorder != "little":
                samples.byteswap()
            # Reject silence with an isolated click. A peak alone is insufficient
            # for a voice sample. Require just 0.2 s of energy in 20 ms frames.
            window = audio.getframerate() // 50
            active = 0
            for i in range(0, len(samples), window):
                if sum(v*v for v in samples[i:i + window]) >= window * 100**2:
                    active += 1
                    if active == 10:
                        break
            if active < 10:
                raise RuntimeError("Səs yazısı çox zəifdir. Mikrofonu yoxlayın.")
        elif duration < .1:
            raise RuntimeError("Səs faylı çox qısadır.")
        elif duration > 7200:
            raise RuntimeError("Ən çoxu iki saatlıq fayl seçin.")
    return round(duration, 2)


def mp3(src, out, cancelled):
    run_ff(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src),
            "-map_metadata", "-1", "-c:a", "libmp3lame", "-b:a", "128k", str(out)], cancelled)
