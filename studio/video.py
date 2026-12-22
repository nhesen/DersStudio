"""Render local video and optional facial animation in private job folders."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from scripts.weights import files_present

Progress = Callable[[float, str], None]
Cancelled = Callable[[], bool]
_ROOT = Path(__file__).resolve().parent.parent
_MAX_SECONDS = 7200
_FPS = 25
_SPEECH_RATE = 16_000
_FRAME_MS = 1000 // _FPS
# The pinned Wav2Lip adapter takes 16 forward mel columns, 80 columns/s.
_LOOKAHEAD = 16 * _SPEECH_RATE // 80
# Centre the forward window on the video frame (about two frames),
# then allow one frame for the observed lead in the bundled GAN model.
_LIP_DELAY_FRAMES = 3
# Exclude playlist, network and script demuxers for user-provided files.
_INPUT = [
    "-protocol_whitelist", "file", "-format_whitelist",
    "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,wav,flac,ogg,mp3,aac,aiff,"
    "png_pipe,jpeg_pipe,webp_pipe,bmp_pipe",
]
_FFMPEG = [
    "ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
    "-filter_complex_threads", "2", "-filter_threads", "2",
    "-nostats", "-progress", "pipe:1",
]
_CODEC = ["-r", str(_FPS), "-c:v", "libx264", "-threads:v", "4", "-preset", "veryfast", "-pix_fmt", "yuv420p"]


def ffmpeg_ready() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _low_vram() -> bool:
    return os.getenv("DERS_LOW_VRAM") == "1"


def face_cuda() -> bool:
    # An external Python is independent of the bundled installation.
    custom = os.environ.get("DERS_FACE_PYTHON")
    return (_ROOT / ".tools" / ".face-cuda").is_file() and (
        not custom or Path(custom).expanduser().absolute().parent.parent == _ROOT / ".face-cuda-venv"
    )


def _face_paths() -> tuple[Path, Path]:
    root = Path(os.environ.get("DERS_FACE_DIR") or _ROOT / ".tools" / "facefusion")
    exe = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    env = ".face-cuda-venv" if face_cuda() else ".face-venv"
    python = Path(os.environ.get("DERS_FACE_PYTHON") or _ROOT / env / exe)
    # Resolving a symlink to python would bypass its virtual environment.
    return root.expanduser().absolute(), python.expanduser().absolute()


def face_installed() -> bool:
    root, python = _face_paths()
    return bool((root / "facefusion.py").is_file() and python.is_file() and shutil.which("curl")
                and files_present("face", root / ".assets" / "models"))


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                timeout=8, capture_output=True, check=False,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if process.poll() is None:
        process.kill()
    process.wait(timeout=10)


def _check(cancelled: Cancelled) -> None:
    if cancelled():
        raise RuntimeError("Video hazırlanması dayandırıldı.")


def _check_gpu_log(data: bytes) -> None:
    # ONNX Runtime can retry on CPU and return success after an allocation error.
    data = data.lower()
    if any(error in data for error in (
        b"out of memory", b"cuda_error_out_of_memory", b"cudaerrormemoryallocation",
        b"failed to allocate memory for requested buffer", b"cudnn_status_alloc_failed",
        b"cublas_status_alloc_failed",
    )):
        raise RuntimeError("FaceFusion üçün videokartın yaddaşı (VRAM) çatmadı. "
                           "GPU istifadə edən proqramları bağlayıb daha kiçik video ilə sınayın.")
    if (b"falling back to" in data and b"cpuexecutionprovider" in data) or (
        b"failed to create cudaexecutionprovider" in data
    ):
        raise RuntimeError("FaceFusion CUDA ilə işləyə bilmədi. CPU-ya keçid dayandırıldı. "
                           "NVIDIA sürücüsünü və CUDA quraşdırmasını yoxlayın.")


def _run(
    command: list[str], *, folder: Path, cancelled: Cancelled, message: str,
    timeout: int = 7200, cwd: Path | None = None,
    update: Callable[[bytes], None] | None = None,
) -> bytes:
    """Poll a private job log instead of filling a pipe during long downloads."""
    _check(cancelled)
    log = folder / "process.log"
    check_gpu = _low_vram() and "cuda" in command
    started = time.monotonic()
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with log.open("wb") as writer, log.open("rb") as reader:
        try:
            process = subprocess.Popen(
                command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=writer,
                stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
                creationflags=flags,
            )
        except OSError as exc:
            raise RuntimeError(message) from exc
        tail = b""
        try:
            while True:
                _check(cancelled)
                if time.monotonic() - started > timeout:
                    raise RuntimeError("Video emalı vaxt həddini keçdi. Daha qısa fraqment sınayın.")
                finished = process.poll() is not None
                block = reader.read(65536)
                if block:
                    if check_gpu:
                        _check_gpu_log(tail[-256:] + block)
                    tail = (tail + block)[-65536:]
                    if update:
                        update(block)
                if finished:
                    if len(block) == 65536:
                        continue
                    break
                try:
                    process.wait(timeout=0.2)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            _stop(process)
    if process.returncode:
        if b"DERS_CUDA_FAILED" in tail:
            if check_gpu:
                raise RuntimeError("FaceFusion CUDA yoxlaması uğursuz oldu. NVIDIA sürücüsünü "
                                   "yoxlayın və --face --cuda ilə yenidən qurun.")
            raise RuntimeError("FaceFusion CUDA işə düşmədi. NVIDIA sürücüsünü yoxlayın "
                               "və ya CPU üçün --face ilə yenidən qurun.")
        if b"no source face" in tail.lower():
            raise RuntimeError("Şəkildə üz tapılmadı. Aydın, öndən çəkilmiş portret seçin.")
        if b"no space left" in tail.lower():
            raise RuntimeError("Videonu hazırlamaq üçün diskdə boş yer çatmır.")
        raise RuntimeError(message)
    return tail


def _probe(path: Path, folder: Path, cancelled: Cancelled) -> dict:
    message = "Media faylı oxunmadı. Formatı və faylın tam yükləndiyini yoxlayın."
    out = _run([
        "ffprobe", "-v", "quiet", *_INPUT, "-show_entries",
        "format=duration:stream=codec_type,duration,width,height,sample_aspect_ratio:"
        "stream_disposition=attached_pic:stream_side_data=rotation",
        "-of", "json", str(path),
    ], folder=folder, cancelled=cancelled, message=message, timeout=30)
    try:
        info = json.loads(out)
        info["streams"] = [s for s in info.get("streams", []) if not s.get("disposition", {}).get("attached_pic")]
        return info
    except ValueError as exc:
        raise RuntimeError(message) from exc


def _duration(info: dict, kind: str) -> float:
    stream = next((s for s in info.get("streams", []) if s["codec_type"] == kind), {})
    if stream:
        for value in (stream.get("duration"), info.get("format", {}).get("duration")):
            try:
                duration = float(value)
                if math.isfinite(duration) and duration > 0:
                    return duration
            except (ValueError, TypeError):
                pass
    raise RuntimeError("Səs və ya video müddəti müəyyən edilmədi. Başqa fayl seçin.")


def _video_info(path: Path, folder: Path, cancelled: Cancelled) -> tuple[Path, dict]:
    info = _probe(path, folder, cancelled)
    _size(info)
    if path.suffix.lower() == ".webm" and not info.get("format", {}).get("duration"):
        # Browser MediaRecorder produces WebM without a duration or seek table.
        # Remux locally before looping it (no re-encoding).
        with tempfile.NamedTemporaryFile(dir=folder, suffix=".mkv", delete=False) as tmp:
            indexed = Path(tmp.name)
        _run([
            *_FFMPEG, *_INPUT, "-i", str(path), "-t", str(_MAX_SECONDS), "-map", "0:V:0",
            "-an", "-map_metadata", "-1", "-c:v", "copy", str(indexed),
        ], folder=folder, cancelled=cancelled, message="WebM videosu hazırlana bilmədi.")
        path = indexed
        info = _probe(path, folder, cancelled)
    _duration(info, "video")
    return path, info


def _size(info: dict, max_width: int = 1920, max_height: int = 1080) -> tuple[int, int]:
    stream = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), {})
    w, h = stream.get("width", 0), stream.get("height", 0)
    if min(w, h) < 2 or max(w, h) > 8192 or w * h > 34_000_000:
        raise RuntimeError("Görüntü ölçüsü dəstəklənmir. Daha kiçik video və ya şəkil seçin.")
    # FFmpeg rotates before scaling. Convert anamorphic source pixels to
    # square display pixels before applying that rotation or fitting an inset.
    sar = re.fullmatch(r"(\d+):(\d+)", stream.get("sample_aspect_ratio") or "")
    if sar:
        num, den = map(int, sar.groups())
        if num and den:
            w = w * num / den
    if any(int(d.get("rotation", 0)) % 180 == 90 for d in stream.get("side_data_list", [])):
        w, h = h, w
    if (max_width, max_height) == (1920, 1080):
        if _low_vram():
            max_width, max_height = 1280, 720
        if h > w:
            max_width, max_height = max_height, max_width
    scale = min(1.0, max_width / w, max_height / h)
    return max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2)


def _loop(path: Path, still: bool = False) -> list[str]:
    looping = ["-loop", "1", "-framerate", str(_FPS)] if still else ["-stream_loop", "-1"]
    return [*_INPUT, *looping, "-i", str(path)]


def _scale(w: int, h: int) -> str:
    return f"fps={_FPS},scale={w}:{h}:flags=lanczos,setsar=1,setpts=PTS-STARTPTS"


def _progress(progress: Progress, start: float, end: float, title: str, duration: float):
    """Read FFmpeg timestamps or FaceFusion frame counters, ignoring download bars."""
    previous = start
    progress(start, title)

    def update(block: bytes) -> None:
        nonlocal previous
        times = re.findall(rb"out_time_us=(\d+)", block)
        # FaceFusion also emits a fast "analysing" pass in frames before inference.
        frames = re.findall(rb"processing:[^\r\n]*?(\d+)/(\d+)\s*\[[^\r\n]*?(?:frame/s|s/frame)", block)
        if times:
            fraction = int(times[-1]) / 1_000_000 / duration
        elif frames:
            done, total = frames[-1]
            fraction = int(done) / max(1, int(total))
        else:
            return
        value = start + (end - start) * min(1.0, fraction)
        if value - previous >= 0.001:
            progress(value, title)
            previous = value

    return update


# FaceFusion 3.9.2 indexes features with int16 at 80 Hz. Short chunks
# prevent overflow (~409s) and bound its voice extraction memory.
_CHUNK_SECONDS = 180


def valid_lip_offset(value: int) -> bool:
    return type(value) is int and -200 <= value <= 200 and value % _FRAME_MS == 0


def _lip_track(audio: Path, track: Path, first: int, count: int,
               offset_ms: int, cancelled: Cancelled) -> None:
    """Build only the model's timing track. Never delay or pad the exported speech."""
    # Anchor every segment to the original clock. Positive values delay the
    # mouth. Only the start of the full recording may need leading silence.
    sample_step = _SPEECH_RATE // _FPS
    position = (first - _LIP_DELAY_FRAMES - offset_ms // _FRAME_MS) * sample_step
    needed = count * sample_step + _LOOKAHEAD
    # Read past each internal cut so the final frames still see real speech.
    # Pad only if the requested window reaches beyond the recording.
    filters = [f"aresample={_SPEECH_RATE}", "asetpts=PTS-STARTPTS"]
    if position < 0:
        filters.append(f"adelay={-position}S:all=1")
    filters.extend([f"apad=whole_len={needed}", f"atrim=end_sample={needed}"])
    _run([
        *_FFMPEG, "-ss", str(max(0, position) / _SPEECH_RATE), *_INPUT, "-i", str(audio),
        "-map", "0:a:0", "-vn", "-af", ",".join(filters), "-ar", str(_SPEECH_RATE),
        "-ac", "1", "-c:a", "pcm_s16le", "-map_metadata", "-1", str(track),
    ], folder=track.parent, cancelled=cancelled, message="Səs sinxronlaşdırma üçün hazırlanmadı.")


def _process_face(
    video: Path, audio: Path, portrait: Path | None, lip_sync: bool, folder: Path,
    info: dict, duration: float, progress: Progress, cancelled: Cancelled, lip_offset_ms: int = 0,
) -> Path:
    low_vram, cuda = _low_vram(), face_cuda()
    if low_vram and not cuda:
        raise RuntimeError("Az VRAM rejimi üçün FaceFusion-u --face --cuda ilə quraşdırın.")
    root, python = _face_paths()
    target, image, track = folder / "presenter.mp4", folder / "portrait.png", folder / "speech.wav"
    failure = "Görüntünü üz emalı üçün hazırlamaq mümkün olmadı."
    sources, processors = [], []
    if portrait is not None:
        size = _size(_probe(portrait, folder, cancelled))
        _run([
            *_FFMPEG, *_INPUT, "-i", str(portrait), "-frames:v", "1",
            "-vf", f"scale={size[0]}:{size[1]},setsar=1", "-threads:v", "1", str(image),
        ], folder=folder, cancelled=cancelled, message=failure, timeout=90)
        sources.append(str(image))
        processors.append("face_swapper")
    if lip_sync:
        sources.append(str(track))
        processors.append("lip_syncer")

    source_length = _duration(info, "video")
    # FFmpeg rejects scientific notation (e.g. 6.0 % 0.6 yields 2.22e-16).
    # Seek on its microsecond clock so loop boundaries restart at zero.
    source_us = max(1, round(source_length * 1_000_000))
    length = duration if lip_sync else min(duration, source_length)
    # Cover every frame touched by the audio. Python round() rounds an even
    # half-frame down, but the final FFmpeg -t cut rounds ties up.
    frames = max(1, math.ceil(length * _FPS))
    chunk_seconds = min(_CHUNK_SECONDS, 12) if low_vram else _CHUNK_SECONDS
    count = math.ceil(length / chunk_seconds)
    segments = []
    for idx in range(count):
        first = idx * frames // count
        frame_count = (idx + 1) * frames // count - first
        seek_us = (first * 1_000_000 // _FPS) % source_us
        seconds = frame_count / _FPS
        lo, hi = 0.04 + 0.76 * idx / count, 0.04 + 0.76 * (idx + 1) / count
        mid = lo + 0.10 * (hi - lo)
        processed = folder / f"segment-{idx}.mp4"
        _run([
            *_FFMPEG, "-ss", f"{seek_us / 1_000_000:.6f}", *_loop(video),
            "-t", str(seconds), "-map", "0:V:0", "-an", "-vf", _scale(*_size(info)),
            *_CODEC, "-crf", "16", "-map_metadata", "-1", str(target),
        ], folder=folder, cancelled=cancelled, message=failure,
            update=_progress(progress, lo, mid, "Görüntü hazırlanır", seconds))
        if lip_sync:
            _lip_track(audio, track, first, frame_count, lip_offset_ms, cancelled)

        # Processor discovery uses paths relative to FaceFusion's checkout.
        # Temporary frames and the job records containing file paths stay private.
        command = [
            str(python), str(Path(__file__).with_name("face_worker.py")), "headless-run",
            "--temp-path", str(folder / "temp"), "--jobs-path", str(folder / "jobs"),
            "--source-paths", *sources, "--target-path", str(target), "--output-path", str(processed),
            "--processors", *processors, "--face-selector-mode", "one",
            "--workflow-strategy", "memory", "--execution-thread-count", "1",
            "--output-video-encoder", "libx264", "--output-video-quality", "90",
            "--output-audio-volume", "0", "--log-level", "info",
        ]
        if low_vram:
            # FaceFusion 3.9.2's bundled yolo_face accepts only its 640x640 default.
            command += ["--video-memory-strategy", "strict"]
        if cuda:
            command += ["--execution-providers", "cuda"]
        fail_face = ("FaceFusion emalı alınmadı. Videoda bir üzün aydın göründüyünü, "
                     "quraşdırmanı və model fayllarını yoxlayın. Lazım gəlsə --face ilə təkrar qurun.")
        device = " · CUDA" if cuda else ""
        title = f"FaceFusion{device} videonu emal edir ({idx+1}/{count})"
        _run(command, cwd=root, folder=folder, cancelled=cancelled, message=fail_face,
             timeout=12 * 3600, update=_progress(progress, mid, hi, title, seconds))
        if not processed.is_file() or abs(_duration(_probe(processed, folder, cancelled), "video") - seconds) > 0.06:
            raise RuntimeError("FaceFusion tam videonu yaratmadı. Daha qısa fraqment sınayın.")
        segments.append(processed)

    if len(segments) == 1:
        return segments[0]
    # The concat list only contains relative, machine-generated file names.
    listing, combined = folder / "segments.txt", folder / "combined.mp4"
    listing.write_text("".join(f"file {p.name}\n" for p in segments), encoding="ascii")
    _run([
        *_FFMPEG, "-f", "concat", "-safe", "1", "-i", str(listing), "-c:v", "copy",
        "-an", str(combined),
    ], folder=folder, cancelled=cancelled, message="Video hissələri birləşdirilə bilmədi.")
    return combined


def render(
    *, video: Path, audio: Path, output: Path, portrait: Path | None, background: Path | None,
    lip_sync: bool, progress: Progress, cancelled: Cancelled, lip_offset_ms: int = 0,
) -> None:
    """Render a teacher video or lower-right inset. Only narration is audible."""
    _check(cancelled)
    if not valid_lip_offset(lip_offset_ms) or (lip_offset_ms and not lip_sync):
        raise RuntimeError("Dodaq sinxronu üçün vaxt düzəlişini yoxlayın.")
    if not ffmpeg_ready():
        raise RuntimeError("FFmpeg və FFprobe tapılmadı. Quraşdırmanı yoxlayın.")
    needs_face = portrait is not None or lip_sync
    if needs_face and not face_installed():
        raise RuntimeError("Üz dəyişdirmə və dodaq sinxronu üçün FaceFusion quraşdırılmalıdır.")

    video, audio = video.resolve(), audio.resolve()
    output = output.absolute()
    if output.is_symlink() or any(output.resolve() == p.resolve() for p in (video, audio, portrait, background) if p):
        raise RuntimeError("Nəticə üçün giriş faylından fərqli yol seçin.")
    output.parent.mkdir(parents=True, exist_ok=True)
    progress(0.01, "Video və səs yoxlanır")
    with tempfile.TemporaryDirectory(prefix=".render-", dir=output.parent) as temp:
        folder = Path(temp)
        video, info = _video_info(video, folder, cancelled)
        duration = _duration(_probe(audio, folder, cancelled), "audio")
        if not 0.04 <= duration <= _MAX_SECONDS:
            raise RuntimeError("Səs müddəti 0,04 saniyədən 2 saata qədər olmalıdır.")
        if needs_face:
            video = _process_face(video, audio, portrait.resolve() if portrait else None, lip_sync,
                                  folder, info, duration, progress, cancelled, lip_offset_ms)

        # A lip-synced track already covers the narration. Looping it could
        # show the opening mouth pose again if a processor drops a frame.
        presenter = [*_INPUT, "-i", str(video)] if lip_sync else _loop(video)
        command = [*_FFMPEG, *presenter, *_INPUT, "-i", str(audio)]
        if background:
            background = background.resolve()
            still = background.suffix.lower() in {".jpg", ".jpeg", ".webp", ".png", ".bmp"}
            if still:
                bg_info = _probe(background, folder, cancelled)
            else:
                background, bg_info = _video_info(background, folder, cancelled)
            w, h = _size(bg_info)
            command += _loop(background, still)
            inset = _size(info, int(w * 0.30), int(h * 0.30))
            gap = max(2, round(min(w, h) * 0.025))
            filters = (
                f"[2:V:0]{_scale(w, h)}[bg];[0:V:0]{_scale(*inset)}[teacher];"
                f"[bg][teacher]overlay=W-w-{gap}:H-h-{gap}:shortest=1[final]"
            )
            command += ["-filter_complex", filters, "-map", "[final]"]
        else:
            command += ["-map", "0:V:0", "-vf", _scale(*_size(info))]
        partial = folder / "result.mp4"
        command += [
            "-map", "1:a:0", "-t", str(duration), "-map_metadata", "-1", "-map_chapters", "-1",
            *_CODEC, "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-ac", "2", "-af", "asetpts=PTS-STARTPTS", "-movflags", "+faststart", str(partial),
        ]
        _run(command, folder=folder, cancelled=cancelled, message="MP4 faylı hazırlana bilmədi.",
             update=_progress(progress, 0.81 if needs_face else 0.04, 0.97, "Video yığılır", duration))
        result = _probe(partial, folder, cancelled)
        if any(abs(_duration(result, k) - duration) > 0.12 for k in ("audio", "video")):
            raise RuntimeError("Nəticənin müddəti səslə uyğun gəlmir. Giriş fayllarını yoxlayın.")
        _check(cancelled)
        os.replace(partial, output)
    progress(1.0, "Video hazırdır")
