"""Project-local setup shared by the Windows and Unix launchers."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

if __package__:
    from .weights import prepare
else:
    from weights import prepare

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools"
FACE = TOOLS / "facefusion"
FACE_SHA = "decc6c9d8f8e014878624452c6e8fe208726b4ec"
WINDOWS = sys.platform == "win32"
PYTHON = Path("Scripts/python.exe" if WINDOWS else "bin/python")
KAGGLE_VERSION = "2.2.6"


def stage(key):
    """Machine-readable setup stages for the private Kaggle runner."""
    if os.environ.get("DERS_SETUP_EVENTS") == "1":
        print("DERS:stage:" + key, flush=True)


def run(*args, cwd=ROOT):
    subprocess.run(args, check=True, cwd=cwd)


def install(py, *args):
    run(py, "-m", "pip", "install", "--disable-pip-version-check",
        "--timeout", "100", "--retries", "5", *args)


def environment(folder):
    py = folder / PYTHON
    if not py.is_file():
        print(f"Python mühiti yaradılır • {folder.name}", flush=True)
        run(sys.executable, "-m", "venv", folder)
    # A partially created venv can have a Python executable even when pip or
    # pyvenv.cfg is missing. Never try installing packages into the base Python.
    probe = """import sys
if sys.prefix == sys.base_prefix or not (3, 11) <= sys.version_info[:2] <= (3, 12) or sys.maxsize <= 2**32:
    sys.exit(2)
try:
    import pip
except ImportError:
    sys.exit(3)
"""
    status = subprocess.run([py, "-I", "-c", probe], stderr=subprocess.DEVNULL).returncode
    if status == 3 and (folder / "pyvenv.cfg").is_file():
        run(py, "-I", "-m", "ensurepip", "--upgrade")
        run(py, "-I", "-c", probe)
    elif status:
        raise RuntimeError(f"{folder.name} mühiti işlək deyil. Qovluğun adını dəyişib təkrar başladın.")
    return py


def fetch_zip(url: str, sha256: str, member_dir: str, destination: Path):
    """Only unpack a verified archive. Never overwrite a preexisting installation."""
    if destination.exists():
        raise RuntimeError(f"Əvvəlki qovluq qorundu. Adını dəyişin və təkrar başlayın: {destination}")
    TOOLS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TOOLS) as temp:
        archive = Path(temp) / "package.zip"
        print(f"Yüklənir • {destination.name}", flush=True)
        with urllib.request.urlopen(url, timeout=120) as response, archive.open("wb") as fh:
            shutil.copyfileobj(response, fh)
        with archive.open("rb") as fh:
            if hashlib.file_digest(fh, "sha256").hexdigest() != sha256:
                raise RuntimeError(f"SHA-256 uyğun gəlmir. Quraşdırma dayandı: {destination.name}")
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(temp)
        (Path(temp) / member_dir).rename(destination)


def ensure_media():
    ff = TOOLS / "ffmpeg"
    if WINDOWS and not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        if not ff.exists():
            fetch_zip(
                "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip",
                "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
                "ffmpeg-9.1-essentials_build", ff,
            )
        os.environ["PATH"] = str(ff / "bin") + os.pathsep + os.environ.get("PATH", "")
    for name in ("ffmpeg", "ffprobe"):
        path = shutil.which(name)
        if not path:
            raise RuntimeError(f"{name} tapılmadı. docs/SETUP.md faylındakı FFmpeg addımına baxın.")
        subprocess.run([path, "-version"], check=True, stdout=subprocess.DEVNULL)


def core(py: Path):
    req = ROOT / "requirements.txt"
    mark = ROOT / ".venv" / ".dersstudio-core"
    recipe = hashlib.sha256(req.read_bytes()).hexdigest()
    check = [py, "-I", "-c", "import fastapi, uvicorn, python_multipart, httpx, websockets.sync.client"]
    current = mark.is_file() and mark.read_bytes() == recipe.encode()
    if not current:
        install(py, "-r", req)
    if subprocess.run(check, stderr=subprocess.DEVNULL).returncode:
        # Pip may still see the installed versions in dist-info after files
        # were lost. Reinstall the packages in this project environment only.
        print("Əsas paketlər bərpa edilir.", flush=True)
        install(py, "--force-reinstall", "-r", req)
        run(*check)
    if not current:
        mark.write_bytes(recipe.encode())


def kaggle_setup(py: Path, *, interactive: bool):
    """Use the local Kaggle CLI's credentials. The UI never handles secrets."""
    # Importing kaggle also tries authentication. Check the package version
    # without an import so setup-only and unattended installs stay offline
    # when the package is already installed.
    version = ("from importlib.metadata import version; import sys; "
               f"sys.exit(version('kaggle') != '{KAGGLE_VERSION}')")
    if subprocess.run([py, "-I", "-c", version], stderr=subprocess.DEVNULL).returncode:
        install(py, f"kaggle=={KAGGLE_VERSION}")
    if not interactive:
        return
    # In 2.2.6 importing the SDK may catch a failed login and still succeed.
    # Check whether the SDK actually selected an authentication method.
    probe = ("from kaggle import api; import sys; "
             "sys.exit(0 if api.config_values.get(api.CONFIG_NAME_AUTH_METHOD) else 11)")

    def credentials():
        return subprocess.run([py, "-I", "-c", probe], timeout=30,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode

    try:
        status = credentials()
        if status == 0:
            return
        if status == 11:
            print("Kaggle səhifəsində profilin saxlandığı hesaba daxil olun. "
                  "Girişi keçmək üçün Ctrl+C basın.", flush=True)
            # The OAuth callback handler can log the callback URL to stderr.
            subprocess.run([py, "-I", "-m", "kaggle", "auth", "login"],
                           stderr=subprocess.DEVNULL, timeout=240)
            if credentials() == 0:
                return
    except (KeyboardInterrupt, subprocess.TimeoutExpired):
        pass
    launcher = "Kaggle_Baslat.cmd" if WINDOWS else "bash start.sh --kaggle"
    print("Kaggle girişi təsdiqlənmədi. Studiya açılır. "
          f"GPU üçün proqramı bağlayıb yenidən başladın ({launcher}).", flush=True)


def voice(py: Path, cuda: bool):
    print("Səs modulu quraşdırılır • model faylları yoxlanacaq.", flush=True)
    req = ROOT / "requirements-voice.txt"
    if sys.platform != "darwin":
        index = "cu128" if cuda else "cpu"
        packages = [s.strip() for s in req.read_text(encoding="utf-8").splitlines()
                    if s.startswith(("torch==", "torchaudio=="))]
        stage("torch")
        install(py, "--index-url", f"https://download.pytorch.org/whl/{index}",
                *(f"{package}+{index}" for package in packages))
    stage("voice")
    install(py, "-r", req, "-r", ROOT / "requirements.txt")
    run(py, "-c", "import torch, torchaudio, soundfile; from omnivoice import OmniVoice")
    if cuda:
        stage("voice_cuda")
        run(py, "-c", "import torch; torch.ones(1, device='cuda').sum().item()")


def face(cuda=False):
    stage("face_download")
    if not shutil.which("curl"):
        raise RuntimeError("FaceFusion üçün curl proqramı tələb olunur.")
    if not (FACE / ".dersstudio-revision").is_file():
        fetch_zip(
            f"https://codeload.github.com/facefusion/facefusion/zip/{FACE_SHA}",
            "ae32b4121612990f99c486700f34d8f102eb14c5ec9a9935f5f3b6826ab0e823",
            f"facefusion-{FACE_SHA}", FACE,
        )
        (FACE / ".dersstudio-revision").write_text(FACE_SHA)
    if (FACE / ".dersstudio-revision").read_text().strip() != FACE_SHA:
        raise RuntimeError("FaceFusion versiyası fərqlidir. docs/SETUP.md faylına baxın.")
    stage("face_packages")
    py = environment(ROOT / (".face-cuda-venv" if cuda else ".face-venv"))
    # The upstream 3.9.2 NumPy and SciPy pins require 3.12+. Use 3.11 wheels
    # for those two dependencies only when the face environment runs 3.11.
    req = (FACE / "requirements.txt").read_text().splitlines()
    version = subprocess.check_output([py, "-c", "import sys;print(sys.version_info.minor)"])
    if version.strip() == b"11":
        fallback = {"numpy": "numpy==2.4.6", "scipy": "scipy==1.17.1"}
        req = [fallback.get(s.split("==")[0], s) for s in req]
    if cuda:
        # Match this FaceFusion revision's CUDA 12 installer. The CPU and
        # CUDA distributions share the same module and must stay isolated.
        req = [s for s in req if not s.startswith("onnxruntime==")]
        req.append("onnxruntime-gpu[cuda,cudnn]==1.24.4")
    install(py, "--only-binary=:all:", *req)
    stage("face_cli")
    run(py, "facefusion.py", "--version", cwd=FACE)
    subprocess.run([py, "facefusion.py", "headless-run", "--help"], cwd=FACE,
                   stdout=subprocess.DEVNULL, check=True)
    if cuda:
        stage("face_cuda")
        try:
            run(py, ROOT / "studio" / "face_worker.py", "--check-cuda", cwd=FACE)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError("FaceFusion CUDA sınağından keçmədi. NVIDIA sürücüsünü yoxlayın "
                               "və ya CPU üçün --face işlədin.") from exc
    return py


def select_face(py: Path, cuda: bool):
    # Commit the new choice only after both the preflight and weight checks.
    marker = TOOLS / ".face-cuda"
    if cuda:
        marker.touch()
    else:
        marker.unlink(missing_ok=True)
    os.environ["DERS_FACE_DIR"] = str(FACE)
    os.environ["DERS_FACE_PYTHON"] = str(py)


def main():
    parser = argparse.ArgumentParser(description="DərsStudio")
    parser.add_argument("--voice", action="store_true", help="Səs modulunu qur")
    parser.add_argument("--face", action="store_true", help="FaceFusion qur")
    parser.add_argument("--full", action="store_true", help="Hər iki AI modulunu qur")
    parser.add_argument("--cuda", action="store_true", help="Seçilən modulları NVIDIA GPU üçün qur")
    parser.add_argument("--kaggle", action="store_true", help="Kaggle GPU bağlantısını qur")
    parser.add_argument("--setup-only", action="store_true", help="Quraşdırmadan sonra çıx")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    opt = parser.parse_args()
    if not ((3, 11) <= sys.version_info[:2] <= (3, 12) and sys.maxsize > 2**32):
        parser.error("Python 3.11 və ya 3.12 (64 bit) tələb olunur.")
    if opt.cuda and (sys.platform not in ("win32", "linux") or platform.machine().lower() not in ("amd64", "x86_64")
                     or not (opt.voice or opt.face or opt.full)):
        parser.error("--cuda üçün Windows/Linux x64 və --voice, --face və ya --full lazımdır.")
    os.environ.update(GRADIO_ANALYTICS_ENABLED="False", HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1")
    stage("core")
    ensure_media()
    py = environment(ROOT / ".venv")
    core(py)
    if opt.kaggle:
        kaggle_setup(py, interactive=not (opt.setup_only or opt.no_browser))
    if opt.voice or opt.full:
        voice(py, opt.cuda)
    if opt.face or opt.full:
        face_py = face(opt.cuda)
    if opt.voice or opt.full:
        stage("voice_weights")
        prepare("voice", TOOLS / "localdoc")
    if opt.face or opt.full:
        stage("face_weights")
        prepare("face", FACE / ".assets" / "models")
        select_face(face_py, opt.cuda)
    stage("ready")
    print("DərsStudio hazırdır.", flush=True)
    if not opt.setup_only:
        args = ["--port", str(opt.port)]
        if opt.no_browser:
            args.append("--no-browser")
        run(py, "run.py", *args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, RuntimeError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        print(f"Xəta • {exc}\nTəlimat: docs/SETUP.md", file=sys.stderr)
        sys.exit(1)
