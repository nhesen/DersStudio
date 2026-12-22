"""Standalone private Kaggle script. Only the verified result goes to /kaggle/working."""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import wave
import zipfile

REQUEST = None  # DERS_REQUEST
REVISION = "f59d4a47bf1364dc9e17dd713f85f037f1183d37"
MANIFEST = "DersStudio_Profil.json"
VOICE = "DersStudio_Ses.wav"
AVATAR = "DersStudio_Avatar.mp4"
LIMITS = {MANIFEST: 64 * 1024, VOICE: 64 * 1024**2, AVATAR: 1024**3}


def validate(request):
    if not isinstance(request, dict) or request.get("format") not in ("wav", "mp4"):
        raise ValueError("WAV və ya MP4 seçin.")
    text, speed, offset = (request.get(k) for k in ("text", "speed", "lip_offset_ms"))
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 30000:
        raise ValueError("1–30 000 simvolluq mətn daxil edin.")
    if type(speed) not in (int, float) or not .75 <= speed <= 1.25:
        raise ValueError("Sürəti 0,75 ilə 1,25 arasında seçin.")
    if type(offset) is not int or offset not in range(-200, 201, 40):
        raise ValueError("Dodaq vaxtını −200 ilə +200 ms arasında 40 ms addımla seçin.")


def _copy_part(stream, size, path):
    if not 0 < size <= LIMITS[path.name]:
        raise ValueError(f"{path.name} boşdur və ya həddən böyükdür.")
    with path.open("xb") as out:
        shutil.copyfileobj(stream, out, length=1024**2)
    if path.stat().st_size != size:
        raise ValueError(f"{path.name} tam oxunmadı.")


def _single(matches):
    if len(matches) != 1:
        raise ValueError("Şəxsi datasetə bir tam DərsStudio profili əlavə edin.")
    return matches[0]


def stage_profile(source: Path, folder: Path, video: bool):
    """Accept one unpacked profile or ZIP. Never extract arbitrary archive paths."""
    folder.mkdir(mode=0o700)
    names = [MANIFEST, VOICE] + ([AVATAR] if video else [])
    anchor = _single([p for p in source.rglob("*") if p.is_file() and
                      (p.name.lower() == MANIFEST.lower() or
                       re.fullmatch(r"dersstudio_profil(?: ?\([0-9]+\))?\.zip", p.name, re.I))])
    if anchor.suffix.lower() == ".zip":
        with zipfile.ZipFile(anchor) as archive:
            entries = [(PurePosixPath(m.filename), m) for m in archive.infolist()
                       if not m.is_dir() and "\\" not in m.filename]
            base = _single([p.parent for p, _ in entries if p.name.lower() == MANIFEST.lower()
                            and not p.is_absolute() and ".." not in p.parts])
            for name in names:
                info = _single([m for p, m in entries if p.parent == base and p.name.lower() == name.lower()])
                with archive.open(info) as stream:
                    _copy_part(stream, info.file_size, folder / name)
    else:
        for name in names:
            part = _single([p for p in anchor.parent.iterdir() if p.is_file() and p.name.lower() == name.lower()])
            with part.open("rb") as stream:
                _copy_part(stream, part.stat().st_size, folder / name)

    try:
        data = json.loads((folder / MANIFEST).read_text(encoding="utf-8-sig"))
        if (not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1
                or not isinstance(data.get("transcript"), str) or not 1 <= len(data["transcript"].strip()) <= 600):
            raise ValueError()
    except (ValueError, RecursionError):
        raise ValueError("Profilin versiyasını və səs nümunəsinin mətnini yoxlayın.") from None
    try:
        with wave.open(str(folder / VOICE)) as audio:
            count = audio.getnframes()
            if not 3 <= count / audio.getframerate() <= 15.15:
                raise wave.Error()
            audio.setpos(count - 1)
            if not audio.readframes(1):
                raise wave.Error()
    except (wave.Error, EOFError, ZeroDivisionError):
        raise ValueError("Səs nümunəsi 3–15 saniyəlik PCM WAV olmalıdır.") from None


def prepare(base: Path, video: bool):
    """Use the same pinned, isolated CUDA environments as the desktop installer."""
    root = base / "DersStudio"
    env = {k: v for k, v in os.environ.items() if not k.startswith((
        "DERS_", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PIP_CONSTRAINT", "PIP_TARGET", "PIP_PREFIX"))}
    env.update(PIP_NO_CACHE_DIR="1", PYTHONNOUSERSITE="1", PYTHONUTF8="1", DO_NOT_TRACK="1",
               PIP_PROGRESS_BAR="off", PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_QUIET="1",
               TOKENIZERS_PARALLELISM="false", GRADIO_ANALYTICS_ENABLED="False", HF_HUB_DISABLE_TELEMETRY="1",
               UV_PYTHON_INSTALL_DIR=str(base / "python"), UV_CACHE_DIR=str(base / "cache"))

    def run(*args, cwd=base, capture=False):
        result = subprocess.run(args, cwd=cwd, env=env, check=True, text=True, capture_output=capture)
        return result.stdout.strip() if capture else None

    if not shutil.which("nvidia-smi") or not run("nvidia-smi", "-L", capture=True):
        raise RuntimeError("GPU ayrılmayıb. Settings → Accelerator → GPU seçin və kvotanı yoxlayın.")
    missing = {("ffmpeg" if tool == "ffprobe" else tool)
               for tool in ("git", "curl", "ffmpeg", "ffprobe") if not shutil.which(tool)}

    def codecs_ok():
        encoders = run("ffmpeg", "-hide_banner", "-encoders", capture=True)
        return " aac " in encoders and "libx264" in encoders

    if video and "ffmpeg" not in missing and not codecs_ok():
        missing.add("ffmpeg")
    if missing:
        run("apt-get", "update", "-qq")
        run("apt-get", "install", "-y", "-qq", *sorted(missing))
        env["PATH"] = "/usr/bin:" + env["PATH"]
        if video and not codecs_ok():
            raise RuntimeError("FFmpeg üçün libx264 və AAC tələb olunur.")

    run("git", "init", "-q", root)
    run("git", "fetch", "-q", "--depth=1", "https://github.com/nhesen/DersStudio.git", REVISION, cwd=root)
    run("git", "checkout", "-q", "--detach", REVISION, cwd=root)
    if run("git", "rev-parse", "HEAD", cwd=root, capture=True) != REVISION:
        raise RuntimeError("DərsStudio versiyası uyğun gəlmir.")
    uv = shutil.which("uv")
    if not uv:
        run(sys.executable, "-m", "pip", "install", "-q", "--target", base / "installer", "uv==0.12.13")
        uv = base / "installer/bin/uv"
    python = root / ".venv/bin/python"
    if not python.is_file():
        run(uv, "venv", "--managed-python", "--python", "3.12", "--seed", root / ".venv", cwd=root)
    # bootstrap verifies PyTorch with a CUDA tensor and, for video, runs an
    # ONNX convolution with CPU fallback disabled before enabling FaceFusion.
    run(python, "-u", "scripts/bootstrap.py", "--full" if video else "--voice", "--cuda", "--setup-only", cwd=root)
    env["HF_HUB_OFFLINE"] = "1"
    return root, python, env


# The worker runs in the freshly installed environment. Pass private text via
# stdin only, and keep diagnostics independent of the transcript and script.
WORKER = r"""
import json, sys
from pathlib import Path
from studio import media, video, voice

def progress(fraction, stage):
    global cuda_confirmed
    # The pinned voice_worker reports its chosen device at the model-load step.
    if fraction == .05:
        cuda_confirmed = "(cuda:" in stage
        if not cuda_confirmed:
            raise RuntimeError("CUDA tələb olunur.")

def stopped():
    return False

cuda_confirmed = False
request = json.load(sys.stdin)
folder = Path(request["folder"])
transcript = json.loads((folder / "DersStudio_Profil.json").read_text(encoding="utf-8-sig"))["transcript"]
reference = folder / "reference.wav"
media.wav(folder / "DersStudio_Ses.wav", reference, reference=True)
audio = folder / "result.wav"
movie = request["format"] == "mp4"
if movie and not (video.face_installed() and video.face_cuda()):
    raise RuntimeError("Üz emalı üçün CUDA tələb olunur.")
voice.synthesize(engine="localdoc", reference=reference, transcript=transcript.strip(),
    text=request["text"].strip(), speed=request["speed"], output=audio,
    progress=progress, cancelled=stopped)
if not cuda_confirmed:
    raise RuntimeError("CUDA aşkarlanmadı.")
if movie:
    video.render(video=folder / "DersStudio_Avatar.mp4", audio=audio, output=folder / "result.mp4",
        portrait=None, background=None, lip_sync=True, lip_offset_ms=request["lip_offset_ms"],
        progress=lambda *args: None, cancelled=stopped)
"""


def render_prepared(request, profile, prepared, destination):
    """Run and validate one lesson, reusing only the installed environment."""
    root, python, env = prepared
    video = request["format"] == "mp4"
    print("Dərs hazırlanır.", flush=True)
    result = subprocess.run([python, "-u", "-c", WORKER], cwd=root, env=env, capture_output=True,
                            input=json.dumps({**request, "folder": str(profile)}).encode())
    path = profile / ("result." + request["format"])
    if result.returncode or not path.is_file():
        raise RuntimeError("Emal alınmadı. Səs nümunəsini, videonu və GPU yaddaşını yoxlayın.")
    maps = ["-map", "0:a:0"] + (["-map", "0:v:0"] if video else [])
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", path, *maps, "-f", "null", "-"],
                   cwd=profile, env=env, check=True, capture_output=True)
    with destination.open("xb") as out:
        try:
            with path.open("rb") as stream:
                shutil.copyfileobj(stream, out)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
    print("Nəticə hazırdır.", flush=True)


def run_job(request, source=Path("/kaggle/input"), output=Path("/kaggle/working")):
    validate(request)
    video = request["format"] == "mp4"
    with tempfile.TemporaryDirectory(prefix="dersstudio-", dir="/tmp" if os.name == "posix" else None) as temp:
        base = Path(temp)
        profile = base / "profile"
        stage_profile(source, profile, video)
        print("Profil yoxlanıldı. CUDA və modellər hazırlanır.", flush=True)
        render_prepared(request, profile, prepare(base, video), output / ("result." + request["format"]))


if __name__ == "__main__" and REQUEST is not None:
    try:
        run_job(REQUEST)
    except (RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
    except (OSError, subprocess.CalledProcessError, zipfile.BadZipFile):
        sys.exit("Quraşdırma və ya fayl yoxlanışı alınmadı. İnterneti, disk yerini və profil paketini yoxlayın.")
