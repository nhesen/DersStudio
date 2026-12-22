"""Private Kaggle rendering via isolated jobs or an attached live session. Never replay a submission."""
import json
import re
import shutil
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from . import live, media, video
from .kaggle_api import KaggleClient, KaggleError
from .storage import allocate, asset_path, read, safe, write
from .workflow import check


DATASET = re.compile(r"(?:https://(?:www\.)?kaggle\.com/datasets/)?"
                     r"([a-z0-9][a-z0-9_-]{0,49}/[a-z0-9][a-z0-9_-]{0,99})/?", re.I)
REF = re.compile(r"[a-zA-Z0-9_-]+/dersstudio-[a-f0-9]{32}/[1-9][0-9]*")
PAUSED = "İzləmə dayandı. Tapşırıq Kaggle-da davam edə bilər. Orada yoxlayın və ya izləməni bərpa edin."
POLL_SECONDS = 12


def dataset_ref(value):
    match = DATASET.fullmatch(value.strip())
    check(match, "Şəxsi dataset linkini və ya istifadəçi/profil adını yazın. Notebook linki uyğun deyil.")
    return match[1].lower()


def runner_script(request):
    source = Path(__file__).with_name("kaggle_runner.py").read_text(encoding="utf-8")
    marker = "REQUEST = None  # DERS_REQUEST"
    if source.count(marker) != 1:
        raise KaggleError("Kaggle emal faylı zədələnib. DərsStudio-nu yeniləyin.")
    # Only literals are inserted. The lesson title, profile, tokens and device paths stay local.
    return source.replace(marker, "REQUEST = " + ascii(request))


def account():
    try:
        return KaggleClient().account()
    except KaggleError as exc:
        raise HTTPException(400, str(exc)) from None
    except Exception:
        raise HTTPException(503, "Kaggle bağlantısını yoxlamaq alınmadı. Kaggle_Baslat.cmd ilə açın.") from None


def start(store, *, text, dataset, consent, name, format, speed, lip_offset_ms, interactive=False):
    check(consent, "Kaggle-da emal üçün icazəni təsdiqləyin.")
    if not interactive:
        dataset = dataset_ref(dataset)
    check(format in {"mp4", "wav"}, "Kaggle üçün MP4 və ya WAV seçin.")
    check(1 <= len(text.strip()) <= 30000, "Mətn 1–30 000 simvol olmalıdır.")
    check(.75 <= speed <= 1.25, "Sürət 0.75–1.25 arasında olmalıdır.")
    check(video.valid_lip_offset(lip_offset_ms) and (not lip_offset_ms or format == "mp4"),
          "MP4 üçün −200 ilə +200 ms arasında 40 ms addımla seçin.")
    check(video.ffmpeg_ready(), "Nəticəni yoxlamaq üçün FFmpeg lazımdır. Kaggle_Baslat.cmd ilə açın.")
    request = dict(text=text.strip(), format=format, speed=speed, lip_offset_ms=lip_offset_ms)
    with store.lock:
        if store.active:
            raise HTTPException(409, "Başqa dərs hazırlanır. Nəticələri yoxlayın.")
        if interactive:
            check(store.live is not None, "Əvvəlcə canlı Kaggle sessiyasına qoşulun.")
        directory, job = allocate(store.jobs)
        job.update(name=name.strip()[:90] or "Adsız dərs", format=format,
                   engine="kaggle_live" if interactive else "kaggle",
                   profile="Kaggle · Canlı" if interactive else "Kaggle GPU", profile_id="", lip_sync=format == "mp4",
                   lip_offset_ms=lip_offset_ms, swap=False, progress=0, duration=0)
        return _launch(store, directory, job, dataset, request)


def resume(store, key):
    with store.lock:
        if store.active:
            raise HTTPException(409, "Başqa dərs izlənilir.")
        directory = safe(store.jobs, key)
        job = read(directory)
        if job.get("engine") == "kaggle_live":
            check(job["status"] in {"error", "stopped"} and job["format"] in {"wav", "mp4"},
                  "Bu iş üçün hazır nəticə axtarmaq olmur.")
            check(store.live is not None, "Əvvəlcə eyni Kaggle sessiyasına qoşulun.")
            check(video.ffmpeg_ready(), "Nəticəni yoxlamaq üçün FFmpeg tələb olunur.")
            return _launch(store, directory, job, None, None)
        check(job.get("engine") == "kaggle" and job["status"] in {"error", "stopped"}
              and isinstance(job.get("remote"), str) and REF.fullmatch(job["remote"]), "Bu tapşırığı bərpa etmək olmur.")
        return _launch(store, directory, job, None, None)


def _launch(store, directory, job, dataset, request):
    store.stop.clear()
    job.update(status="running", message="Kaggle bağlantısı yoxlanılır.")
    write(directory, job)
    store.active = job["id"]
    store.thread = threading.Thread(target=_run, args=(store, directory, job, dataset, request), daemon=True)
    try:
        store.thread.start()
    except Exception:
        store.active = None
        job.update(status="error", message="İzləməni başlatmaq alınmadı.")
        write(directory, job)
        raise
    return {"id": job["id"]}


def _batch(store, job, dataset, request, output, update):
    client = KaggleClient()
    if request is not None:
        if store.stop.is_set():
            return
        update("Şəxsi profil yoxlanılır və Kaggle-a göndərilir.")
        ref = client.submit(dataset, "dersstudio-" + job["id"], runner_script(request))
        if not REF.fullmatch(ref):
            raise KaggleError("Kaggle iş ünvanını təsdiqləmədi. Hesabınızdakı Code bölməsini yoxlayın.")
        # Persist the exact version even if the app closed while the push was in flight.
        update("Tapşırıq Kaggle-a göndərildi.", remote=ref)
    ref = job["remote"]
    deadline = time.monotonic() + 3 * 3600
    attempts = 0
    while not store.stop.is_set():
        if time.monotonic() >= deadline:
            raise KaggleError("İzləmə vaxtı bitdi. Kaggle-da yoxlayın və ya izləməni bərpa edin.")
        try:
            status = client.status(ref)
            attempts = 0
        except KaggleError:
            attempts += 1
            if attempts >= 5:
                raise
            update("Kaggle ilə əlaqə kəsildi. Yenidən yoxlanılır.")
            store.stop.wait(POLL_SECONDS)
            continue
        if status == "complete":
            break
        if status not in {"queued", "running"}:
            raise KaggleError("Kaggle işi dayandı. Kaggle-da Logs bölməsini, profil fayllarını və GPU kvotasını yoxlayın.")
        msg = ("Kaggle növbəsindədir. Emal hələ başlamayıb. Eyni işi təkrar göndərməyin."
               if status == "queued" else "Kaggle-da quraşdırma və emal gedir.")
        if job["message"] != msg:
            update(msg)
        store.stop.wait(POLL_SECONDS)
    if store.stop.is_set():
        return
    update("Nəticə endirilir və yoxlanılır.")
    client.download(ref, output)


def _run(store, folder, job, dataset, request):
    def update(message, **changes):
        with store.lock:
            job.update(message=message, **changes)
            write(folder, job)

    work = folder / "work"
    try:
        work.mkdir(mode=0o700, exist_ok=True)
        output = work / ("output." + job["format"])
        if job["engine"] == "kaggle_live":
            if request is None:
                live.recover(store, job, output, update)
            else:
                live.render(store, job, request, output, update)
        else:
            _batch(store, job, dataset, request, output, update)
        if store.stop.is_set():
            return
        streams, length = media.probe(output)
        if "audio" not in streams or (job["format"] == "mp4" and "video" not in streams) or length < .1:
            raise KaggleError("Kaggle-dan gələn media natamamdır.")
        with store.lock:
            if store.stop.is_set():
                return
            size = output.stat().st_size
            output.replace(folder / output.name)
            job.update(status="done", progress=100, message="Hazırdır", duration=round(length, 2), size=size)
    except Exception as exc:
        message = str(exc) if isinstance(exc, (KaggleError, live.LiveError)) else "Kaggle işi tamamlanmadı. Hesabı və bağlantını yoxlayın."
        job.update(status="error", message=message[:360])
    finally:
        shutil.rmtree(work, ignore_errors=True)
        with store.lock:
            if store.stop.is_set() and job["status"] != "done":
                if job["engine"] == "kaggle_live":
                    message = "İzləmə dayandı. Emal davam edə bilər. Hazır faylı tapmaq üçün “Nəticəni yoxla” seçin."
                else:
                    message = PAUSED if job.get("remote") else "İzləmə dayandı. Kaggle-da Code bölməsini yoxlayın."
                job.update(status="stopped", message=message)
            try:
                write(folder, job)
            finally:
                store.active = store.audio_source = None


def profile_pack(store, key):
    """Prepare an offline ZIP for a user-controlled private dataset upload."""
    folder = safe(store.profiles, key)
    profile = read(folder)
    check(profile.get("reference"), "Əvvəlcə səs nümunəsi olan profil yaradın.")
    tmp = Path(tempfile.mkdtemp(prefix="ders-profile-"))
    try:
        bundle = tmp / "DersStudio_Profil.zip"
        with zipfile.ZipFile(bundle, "w") as z:
            z.writestr("DersStudio_Profil.json", json.dumps(
                {"schema": 1, "transcript": profile["transcript"]}, ensure_ascii=False))
            z.write(asset_path(folder, profile, "reference"), "DersStudio_Ses.wav")
            if profile.get("video"):
                path = asset_path(folder, profile, "video")
                silent = tmp / "avatar.mp4"
                media.run_ff(["ffmpeg", "-nostdin", "-v", "error", *media.INPUT, "-i", str(path),
                              "-map", "0:v:0", "-an", "-map_metadata", "-1", "-c:v", "libx264",
                              "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                              "-preset", "veryfast", "-crf", "17", str(silent)], timeout=900)
                check(silent.stat().st_size <= 1024**3, "Daha qısa video seçin.")
                z.write(silent, "DersStudio_Avatar.mp4")
        return FileResponse(bundle, filename=bundle.name, background=BackgroundTask(shutil.rmtree, tmp, True))
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
