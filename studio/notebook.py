"""Build a private interactive Kaggle notebook locally. No remote side effects."""
from pathlib import Path

from .kaggle_runner import validate


INTRO = """# DərsStudio · Kaggle GPU

1. Notebooku **Private** saxlayın. **Add Input → Your Work** ilə bir şəxsi DərsStudio profilini qoşun.
2. **Settings → Accelerator → GPU T4 x2** seçin və interneti aktiv edin.
3. Aşağıda dərs mətnini yoxlayın. Yalnız səs və görüntü sahibinin icazəsi ilə redaktorda **Run All** seçin.

Eyni dərs artıq Kaggle-da işləyirsə, onu yenidən başlatmayın. İlk açılışda modellər endirilir.
Hazır faylı sessiyanı bağlamazdan əvvəl **Output → /kaggle/working** bölməsindən endirin.
"""

EDIT = """## Dərs mətni

Yeni dərs üçün **METN** sətrindəki yazını dırnaq arasında dəyişin və yalnız bu xanada **Shift + Enter** basın.
Səsi ayrıca yoxlamaq üçün **FORMAT** dəyərini `"wav"`, video üçün `"mp4"` edin.
**SURET** 0.75–1.25 aralığındadır. **DODAQ_MS** videoda −200 ilə 200 arasında 40 ms addımla dəyişir.
"""

INTERACTIVE = '''
import uuid

if globals().get("_ders_revision") != REVISION or not _ders_base.is_dir():
    _ders_base = Path(tempfile.mkdtemp(prefix="dersstudio-", dir="/tmp"))
    _ders_revision = REVISION
    _ders_setup = None
    _ders_video = False


def ders(text, fmt, speed, offset, source=Path("/kaggle/input"), output=Path("/kaggle/working"),
         *, job_id=None, progress=None):
    global _ders_setup, _ders_video
    movie = fmt == "mp4"
    request = dict(text=text, format=fmt, speed=speed, lip_offset_ms=offset if movie else 0)
    validate(request)
    if job_id is not None and not re.fullmatch("[a-f0-9]{32}", job_id):
        raise ValueError("Dərs nömrəsi düzgün deyil.")
    destination = output / ("DersStudio_" + (job_id or uuid.uuid4().hex[:10]) + "." + fmt)
    if destination.exists():
        raise FileExistsError("Dərs artıq hazırlanıb.")
    with tempfile.TemporaryDirectory(dir=_ders_base) as temp:
        profile = Path(temp) / "profile"
        try:
            stage_profile(source, profile, movie)
        except (ValueError, zipfile.BadZipFile) as exc:
            raise ValueError(f"Add Input ilə bir DərsStudio profili qoşun. {exc}") from None
        print("Profil yoxlanıldı.", flush=True)
        if _ders_setup is None or (movie and not _ders_video):
            if progress:
                progress("prepare")
            print("GPU yoxlanır və modellər quraşdırılır. İnternet açıq olmalıdır.", flush=True)
            _ders_setup = prepare(_ders_base, movie)
            _ders_video = movie
        else:
            print("Hazır mühit istifadə olunur.", flush=True)
        if progress:
            progress("render")
        render_prepared(request, profile, _ders_setup, destination)
    return destination


def netice(path):
    from IPython.display import Audio, FileLink, Video, display

    print("Fayl hazırdır. Output bölməsindən endirin.", path)
    display(FileLink(os.path.relpath(path)))
    if path.stat().st_size <= 12 * 1024**2:
        display(Video(filename=str(path), embed=True, width=720) if path.suffix == ".mp4"
                else Audio(filename=str(path)))


print("DərsStudio hazırdır. Mətn və ayarlar son xanadadır.")
'''


def build_notebook(request):
    validate(request)
    if request["format"] == "wav" and request["lip_offset_ms"]:
        raise ValueError("Dodaq vaxtı yalnız MP4 üçündür.")
    runner = Path(__file__).with_name("kaggle_runner.py").read_text(encoding="utf-8")
    # Use Python literals, even for scripts containing quotes or code-like lines.
    lesson = (
        f'METN = {request["text"].strip()!r}\n'
        f'FORMAT = {request["format"]!r}\n'
        f'SURET = {request["speed"]!r}\n'
        f'DODAQ_MS = {request["lip_offset_ms"]!r}\n\n'
        'netice(ders(METN, FORMAT, SURET, DODAQ_MS))\n'
    )

    def cell(key, kind, source):
        result = dict(id=key, cell_type=kind, metadata={}, source=source.splitlines(keepends=True))
        if kind == "code":
            result.update(execution_count=None, outputs=[])
        return result

    setup = cell("ders-engine", "code", runner + "\n" + INTERACTIVE)
    setup["metadata"] = {"jupyter": {"source_hidden": True}}
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                     "language_info": {"name": "python"}, "accelerator": "GPU"},
        "cells": [cell("ders-start", "markdown", INTRO), setup,
                  cell("ders-guide", "markdown", EDIT), cell("ders-text", "code", lesson)],
    }
