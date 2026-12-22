"""Standalone private Kaggle script. Only the verified result goes to /kaggle/working."""
from __future__ import annotations

import errno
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
REVISION = "c8b4c1097433c73dfd211d830742552828b262ab"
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


SETUP_STAGES = {
    "core": "Əsas Python paketləri",
    "torch": "PyTorch və CUDA paketləri",
    "voice": "OmniVoice səs modulu",
    "voice_cuda": "Səs üçün CUDA sınağı",
    "face_download": "FaceFusion arxivi",
    "face_packages": "FaceFusion paketləri",
    "face_cli": "FaceFusion-un işə salınması",
    "face_cuda": "FaceFusion üçün ONNX və CUDA sınağı",
    "voice_weights": "LocalDoc model faylları",
    "face_weights": "FaceFusion model faylları",
    "ready": "Quraşdırma tamamlandı",
}
SETUP_TIPS = {
    "missing_lib": "Tələb olunan kitabxana yüklənmədi. DərsStudio-nu yeniləyib yeni sessiyada sınayın.",
    "cuda": "GPU sınağı alınmadı. Kaggle-da GPU T4 x2 seçib yeni sessiyaya qoşulun.",
    "cuda304": "CUDA 304 xətası baş verdi. DərsStudio-nu yeniləyib MP4-ü yenidən sınayın. "
               "Bu arada səsi WAV formatında hazırlaya bilərsiniz.",
    "disk": "Kaggle-da boş disk yeri çatmır. Fayllarınızı endirib yeni sessiya açın.",
    "network": "Fayl endirilmədi. Kaggle-da interneti yoxlayıb yenidən sınayın.",
    "pip": "Python paketlərinin uyğun versiyaları tapılmadı. DərsStudio-nu yeniləyin.",
    "unknown": "Bu mərhələnin adını xəta ilə birlikdə bildirin.",
}


class SetupError(RuntimeError):
    def __init__(self, stage, reason):
        self.stage = stage if stage in SETUP_STAGES else "install"
        self.reason = reason if reason in SETUP_TIPS else "unknown"
        message = "Quraşdırma dayandı"
        if self.stage in SETUP_STAGES:
            message += " • " + SETUP_STAGES[self.stage]
        tip = SETUP_TIPS[self.reason]
        if self.stage == "face_cuda" and self.reason == "cuda":
            tip = "DərsStudio-nu yeniləyib GPU T4 x2 ilə MP4-ü yenidən sınayın. Səsi ayrıca WAV kimi hazırlaya bilərsiniz."
        super().__init__(message + ". " + tip)


def _setup_reason(line):
    text = line.casefold()
    for reason, clues in (
        ("disk", ("no space left", "disk quota exceeded", "diskdə yer çatmır")),
        ("missing_lib", ("cannot open shared object", "undefined symbol", "no module named", "importerror:")),
        ("cuda304", ("cuda failure 304", "cuda error 304", "cuda driver initialization failed (304)")),
        ("cuda", ("ders_cuda_failed", "cuda error", "cuda sınağından keçmədi",
                  "no nvidia driver")),
        ("network", ("timed out", "connection failed", "connection refused", "name resolution",
                     "network is unreachable", "http error", "urlopen error", "tam endirilmədi")),
        ("pip", ("could not find a version", "no matching distribution", "resolutionimpossible")),
    ):
        if any(clue in text for clue in clues):
            return reason
    return "unknown"


def _run_installer(args, root, env):
    """Relay only known stages and bounded counters. Logs may include signed URLs."""
    stage, reason, counter = "install", "unknown", None
    with subprocess.Popen(args, cwd=root, env={**env, "DERS_SETUP_EVENTS": "1"},
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace") as proc:
        for raw in proc.stdout:
            line = raw.strip()
            key = line.removeprefix("DERS:stage:")
            if key != line and key in SETUP_STAGES:
                stage, reason, counter = key, "unknown", None
                print("DERS:stage:" + stage, flush=True)
            elif stage in ("voice_weights", "face_weights") and (
                    match := re.match(r"Model ([1-9][0-9]?)/([1-9][0-9]?) • ", line)):
                if int(match[1]) <= int(match[2]):
                    counter = f"{match[1]}/{match[2]}"
                    print(f"DERS:model:{stage}:{counter}", flush=True)
            elif counter and re.fullmatch(r"(?:100|[1-9]?[0-9])%", line):
                print(f"DERS:model:{stage}:{counter}:{line}", flush=True)
            elif reason == "unknown" or stage == "face_cuda":
                clue = _setup_reason(line)
                if reason == "unknown" or clue == "cuda304":
                    reason = clue
        if proc.wait():
            raise SetupError(stage, reason)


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
        result = subprocess.run(args, cwd=cwd, env=env, check=True, text=True, capture_output=True)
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
    _run_installer((python, "-u", "scripts/bootstrap.py", "--full" if video else "--voice",
                    "--cuda", "--setup-only"), root, env)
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
    # A reconnecting client must never find a half-written output. Stage on
    # the destination filesystem, then publish the finished bytes without
    # replacing an existing lesson (even if another writer raced this one).
    with tempfile.TemporaryDirectory(dir=destination.parent) as pending:
        staged = Path(pending) / "media.part"
        with staged.open("xb") as out, path.open("rb") as stream:
            shutil.copyfileobj(stream, out)
        try:
            os.link(staged, destination)
        except OSError as exc:
            if exc.errno not in (errno.EOPNOTSUPP, errno.ENOSYS, errno.EPERM, errno.EXDEV):
                raise
            # Some cloud mounts only support rename. Reserve the final name
            # exclusively before replacing our own empty placeholder.
            with destination.open("xb"):
                pass
            try:
                os.replace(staged, destination)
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
