"""Personal Windows trial. No remote job, notebook, token or existing studio needed."""
from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from scripts import bootstrap as setup
from studio import media, storage, video, voice
from studio.kaggle_runner import AVATAR, MANIFEST, VOICE, stage_profile

ROOT = setup.ROOT
SAMPLE = "Salam, əziz tələbələr!"
ARCHIVE = "DersStudio_Profil.zip"


def configure():
    for key in ("DERS_FACE_DIR", "DERS_FACE_PYTHON", "DERS_VOICE_PYTHON",
                "DERS_LOCALDOC_MODEL", "DERS_VOICE_CPU"):
        os.environ.pop(key, None)
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    os.environ.update(DERS_LOW_VRAM="1", DERS_HOME=str(base / "DersStudio-RTX"),
                      GRADIO_ANALYTICS_ENABLED="False", HF_HUB_DISABLE_TELEMETRY="1",
                      DO_NOT_TRACK="1")


def check_gpu():
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            print(subprocess.check_output([smi, "--query-gpu=name,memory.total,memory.free,driver_version",
                                           "--format=csv"], text=True, timeout=15).strip())
        except (OSError, subprocess.SubprocessError):
            print("nvidia-smi cavab vermədi. CUDA ayrıca yoxlanacaq.")
    print(f"Diskdə {shutil.disk_usage(ROOT).free / 2**30:.1f} GiB boş yer var.")
    # Do not download the large wheels for a machine without a usable driver.
    try:
        setup.run(sys.executable, "-I", "-c",
                  "import ctypes as c,sys; d=c.WinDLL('nvcuda.dll'); n=c.c_int(); "
                  "sys.exit(int(bool(d.cuInit(0) or d.cuDeviceGetCount(c.byref(n)) or n.value<1)))")
    except subprocess.CalledProcessError:
        raise RuntimeError("NVIDIA kartı açılmadı. Sürücünü yoxlayıb nvidia-smi əmrini sınayın.") from None


def prepare_voice():
    print("1/4 • PyTorch, CUDA və Azərbaycan dili modeli yoxlanılır.")
    py = Path(sys.executable)
    folder = setup.TOOLS / "localdoc"
    # CPU wheels satisfy a plain torch==... requirement. Upgrade them even if
    # the user has already downloaded the model for the regular CPU launcher.
    try:
        cuda_packages = all("+cu" in importlib.metadata.version(pkg) for pkg in ("torch", "torchaudio"))
    except importlib.metadata.PackageNotFoundError:
        cuda_packages = False
    if not cuda_packages or not voice.voice_installed() or not (folder / ".complete").is_file():
        setup.voice(py, cuda=True)
        importlib.invalidate_caches()
    if not (folder / ".complete").is_file() or voice.localdoc_incomplete():
        setup.prepare("voice", folder)
    # A child process releases its CUDA context before the real synthesis starts.
    try:
        setup.run(py, "-I", "-c", "import torch; torch.ones(1,device='cuda:0').sum().item(); "
                  "print('PyTorch CUDA OK -',torch.cuda.get_device_name(0))")
    except subprocess.CalledProcessError:
        raise RuntimeError("PyTorch CUDA sınağı alınmadı. NVIDIA sürücüsünü yoxlayın.") from None


def prepare_face():
    print("3/4 • FaceFusion və dodaq sinxronu üçün CUDA yoxlanılır.")
    if not (video.face_cuda() and video.face_installed()):
        py = setup.face(cuda=True)
        setup.prepare("face", setup.FACE / ".assets" / "models")
        setup.select_face(py, True)
    else:
        setup.run(ROOT / ".face-cuda-venv" / setup.PYTHON, ROOT / "studio" / "face_worker.py",
                  "--check-cuda", cwd=setup.FACE)
    if not (video.face_cuda() and video.face_installed()):
        raise RuntimeError("FaceFusion CUDA quraşdırması tamamlanmadı.")


def unpack(archive, temp):
    source = temp / "input"
    source.mkdir()
    shutil.copyfile(archive, source / ARCHIVE)
    folder = temp / "profile"
    stage_profile(source, folder, True)
    duration = media.wav(folder / VOICE, folder / "ref.wav", reference=True)
    kinds, seconds = media.probe(folder / AVATAR)
    if "video" not in kinds or seconds <= 0:
        raise RuntimeError("Profilin avatar videosu oxunmadı.")
    transcript = json.loads((folder / MANIFEST).read_text(encoding="utf-8-sig"))["transcript"]
    return folder, transcript.strip(), duration


def import_profile(store, folder, transcript, duration):
    # Persist a local profile only when the user asks for the Studio interface.
    digest = hashlib.sha256(transcript.encode())
    for name in ("ref.wav", AVATAR):
        with (folder / name).open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    tag = digest.hexdigest()
    for entry in storage.records(store.profiles):
        if entry.get("source_hash") == tag:
            p = storage.safe(store.profiles, entry["id"])
            if all((p / name).is_file() for name in ("ref.wav", "clip.mp4")):
                return
    dest, entry = storage.allocate(store.profiles)
    try:
        shutil.copyfile(folder / AVATAR, dest / "clip.mp4")
        shutil.copyfile(folder / "ref.wav", dest / "ref.wav")
        entry.update(name="Müəllim · RTX", reference="ref.wav", duration=duration,
                     transcript=transcript, video="clip.mp4", consent=True, source_hash=tag)
        storage.write(dest, entry)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise


def progress(fraction, message):
    print(f"{fraction:4.0%}  {message}")


def speak(folder, transcript, text, audio):
    def report(fraction, message):
        nonlocal confirmed
        if fraction == .05:
            confirmed = ("(cpu)" if cpu else "(cuda:") in message
            if not confirmed:
                raise RuntimeError("Gözlənilən səs cihazı açılmadı.")
        progress(fraction, message)

    print("2/4 • Səs yaradılır. Səs kodeki CPU-da işləyir.")
    for cpu in (False, True):
        confirmed = False
        if cpu:
            os.environ["DERS_VOICE_CPU"] = "1"
        try:
            voice.synthesize(engine="localdoc", reference=folder / "ref.wav", transcript=transcript,
                             text=text, speed=1.0, output=audio, progress=report, cancelled=lambda: False)
            if not confirmed:
                raise RuntimeError("Səs modelinin işlədiyi cihaz təsdiqlənmədi.")
            return "CPU" if cpu else "CUDA"
        except voice.VoiceMemoryError:
            if cpu or input("GPU yaddaşı çatmadı. Təkcə səsi CPU-da təkrar sınamaq üçün 1 yazın. ").strip() != "1":
                raise
        finally:
            os.environ.pop("DERS_VOICE_CPU", None)


def trial(folder, transcript, text, result):
    start = time.perf_counter()
    timings = []

    def record(label, since):
        now = time.perf_counter()
        timings.append(f"{label} • {now - since:.1f} san.")
        print(timings[-1])
        (result / "Vaxt.txt").write_text("\n".join(timings) + "\n", encoding="utf-8-sig")
        return now

    prepare_voice()
    ready = record("Səs üçün hazırlıq", start)
    audio = result / "Ses.wav"
    device = speak(folder, transcript, text, audio)
    ended = record("Səsləndirmə · " + device, ready)
    print("Səs hazırdır •", audio)
    prepare_face()
    ready = record("Video üçün hazırlıq", ended)
    print("4/4 • Dodaqlar səsə uyğunlaşdırılır. MP4 yoxlanacaq.")
    temp = folder / "pending.mp4"
    video.render(video=folder / AVATAR, audio=audio, output=temp, portrait=None, background=None,
                 lip_sync=True, lip_offset_ms=0, progress=progress, cancelled=lambda: False)
    media.run_ff(["ffmpeg", "-nostdin", "-v", "error", "-xerror", *media.INPUT, "-i", str(temp),
                  "-map", "0:a:0", "-map", "0:v:0", "-f", "null", "-"])
    shutil.move(temp, result / "Ders.mp4")
    record("Dodaq sinxronu · CUDA, montaj və yoxlama", ready)
    record("Hazırlıq daxil olmaqla sınaq", start)
    print("Hazırdır •", result / "Ders.mp4")


def main():
    if sys.prefix == sys.base_prefix or Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        raise RuntimeError("Quraşdırma üçün RTX_Sina.cmd faylını açın.")
    configure()
    archive = ROOT / ARCHIVE
    if not archive.is_file():
        raise RuntimeError(f"{ARCHIVE} faylını RTX_Sina.cmd ilə eyni qovluğa qoyun.")
    print("\nDərsStudio • Yerli RTX sınağı\nİlk dəfə proqram və modellər internetdən endirilir.")
    print("1  Qısa video yarat  · ", SAMPLE)
    print("2  Profili bu kompüterdə saxla və Studiyanı aç  ·  öz mətnini yaz")
    mode = input("Səs və görüntüdən istifadəyə icazəniz varsa, 1 və ya 2 seçin. Çıxmaq üçün Enter basın. ").strip()
    if mode not in ("1", "2"):
        return
    check_gpu()
    setup.ensure_media()
    store = storage.Store(storage.home())
    with store.session(), tempfile.TemporaryDirectory() as tmp:
        folder, transcript, duration = unpack(archive, Path(tmp))
        if mode == "1":
            parent = ROOT / "Netice"
            parent.mkdir(exist_ok=True)
            result = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=parent))
            try:
                trial(folder, transcript, SAMPLE, result)
            finally:
                if (result / "Ses.wav").is_file():
                    try:
                        os.startfile(str(result))
                    except OSError:
                        print("Nəticə qovluğu •", result)
            return
        prepare_voice()
        prepare_face()
        import_profile(store, folder, transcript, duration)
    setup.run(sys.executable, "run.py", "--port", "8766", "--local-studio")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        sys.exit(f"Xəta • {exc}\nYenidən sınamaq üçün eyni qovluqda RTX_Sina.cmd faylını açın.")
