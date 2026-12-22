"""Local UI and same-origin HTTP interface."""
import shutil
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import cloud, external, live, media, video, voice, workflow
from .notebook import build_notebook
from .storage import Store, home, records, safe, read, write, allocate, asset_path, output_path

STATIC = Path(__file__).resolve().parents[1] / "static"


def error(message, status=400):
    return JSONResponse({"detail": message}, status_code=status)


def create_app(data_dir: Path | None = None, *, on_ready=None) -> FastAPI:
    store = Store(data_dir or home())
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifetime(app):
        with store.session():
            if on_ready:
                on_ready()
            yield

    api = FastAPI(title="DərsStudio", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifetime)

    @api.middleware("http")
    async def local_only(request: Request, call_next):
        h = request.headers
        if request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
            return error("Yalnız yerli giriş mümkündür.", 403)
        if (h.get("origin") and h["origin"] != f"http://{h.get('host')}") or h.get("sec-fetch-site") == "cross-site":
            return error("Kənar sorğu qəbul edilmir.", 403)
        if request.method not in {"GET", "HEAD"}:
            if not secrets.compare_digest(h.get("x-ders-token", "").encode(), token.encode()):
                return error("Səhifəni yeniləyin.", 403)
            if h.get("transfer-encoding") or not h.get("content-length", "0").isdigit():
                return error("Fayl ölçüsü məlum deyil.", 411)
            if int(h.get("content-length", "0")) > 2600 * media.MiB:
                return error("Ümumi yükləmə həddi 2600 MB-dır.", 413)
        res = await call_next(request)
        res.headers.update({
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; media-src 'self' blob:; img-src 'self' data: blob:; "
                                       "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
                                       "base-uri 'none'; object-src 'none'; form-action 'self'",
        })
        return res

    @api.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        return error("Məcburi sahələri və fayl formatını yoxlayın.", 422)

    @api.exception_handler(RuntimeError)
    async def media_error(_, exc):
        return error(str(exc)[:380])

    @api.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @api.get("/api/state")
    def state():
        tools = {"ffmpeg": video.ffmpeg_ready(), "voice": voice.voice_installed(), "face": video.face_installed()}
        with store.lock:
            profiles = [{k: v for k, v in p.items() if k != "transcript"} for p in records(store.profiles)]
            jobs = records(store.jobs)
            # An upload can still fail before its job becomes visible.
            active = store.active if any(j["id"] == store.active for j in jobs) else None
            return dict(token=token, profiles=profiles, jobs=jobs, active=active, tools=tools, live=live.status(store),
                        localdoc_incomplete=voice.localdoc_incomplete(), face_cuda=video.face_cuda())

    @api.get("/api/voices")
    def vstudio():
        return external.voices()

    @api.post("/api/profiles")
    def add_profile(name: str = Form(...), consent: bool = Form(False), transcript: str = Form(""),
                    reference: UploadFile | None = None, video: UploadFile | None = None,
                    portrait: UploadFile | None = None, clip_audio: bool = Form(False)):
        workflow.check(consent, "Profil üçün səs və görüntü sahibinin razılığı lazımdır.")
        workflow.check(1 <= len(name.strip()) <= 64, "Profil adını daxil edin.")
        workflow.check(reference or video or portrait, "Profilə ən azı bir fayl əlavə edin.")
        workflow.check(not clip_audio or video, "Səs üçün video seçin.")
        if clip_audio or reference:
            workflow.check(1 <= len(transcript.strip()) <= 600, "Nümunədə deyilən sözləri dəqiq yazın.")
        folder, p = allocate(store.profiles)
        try:
            p.update(name=name.strip(), consent=True)
            clip = None
            if video:
                clip = media.upload(video, folder, "clip", media.VIDEO, 1024)
                p.update(video=clip.name)
            if portrait:
                p.update(portrait=media.upload(portrait, folder, "portrait", media.PICTURE, 24).name)
            if reference or clip_audio:
                src = clip if clip_audio else media.upload(reference, folder, "refsrc", media.AUDIO | media.VIDEO, 64)
                duration = media.wav(src, folder / "ref.wav", reference=True)
                if not clip_audio:
                    src.unlink()
                p.update(reference="ref.wav", duration=duration, transcript=transcript.strip())
            with store.lock:
                write(folder, p)
            return {k: v for k, v in p.items() if k != "transcript"}
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    @api.get("/api/profiles/{key}/{asset}")
    def sample(key: str, asset: str):
        folder = safe(store.profiles, key)
        p = read(folder)
        return FileResponse(asset_path(folder, p, asset))

    @api.delete("/api/profiles/{key}")
    def delete_profile(key: str):
        with store.lock:
            if store.active:
                raise HTTPException(409, "Emal tamamlanana qədər profili silmək olmaz.")
            shutil.rmtree(safe(store.profiles, key))
        return {"ok": True}

    @api.post("/api/profiles/{key}/pack")
    def profile_pack(key: str):
        return cloud.profile_pack(store, key)

    @api.post("/api/kaggle/account")
    def kaggle_account():
        return cloud.account()

    @api.post("/api/kaggle/live/connect")
    def live_connect(url: str = Form(..., max_length=8500)):
        return live.connect(store, url)

    @api.post("/api/kaggle/live/disconnect")
    def live_disconnect():
        return live.disconnect(store)

    @api.post("/api/kaggle/live/jobs")
    def live_job(text: str = Form(...), name: str = Form(""), format: str = Form("mp4"),
                 consent: bool = Form(False), speed: float = Form(1), lip_offset_ms: int = Form(0)):
        return cloud.start(store, dataset=None, text=text, name=name, format=format, consent=consent,
                           speed=speed, lip_offset_ms=lip_offset_ms, interactive=True)

    @api.post("/api/kaggle/notebook")
    def kaggle_notebook(text: str = Form(...), format: str = Form("mp4"),
                        speed: float = Form(1), lip_offset_ms: int = Form(0)):
        try:
            doc = build_notebook(dict(text=text, format=format, speed=speed, lip_offset_ms=lip_offset_ms))
        except ValueError as exc:
            return error(str(exc))
        return JSONResponse(doc, media_type="application/x-ipynb+json",
                            headers={"Content-Disposition": 'attachment; filename="DersStudio_Interactive.ipynb"'})

    @api.post("/api/kaggle/jobs")
    def kaggle_job(dataset: str = Form(...), text: str = Form(...), name: str = Form(""),
                   format: str = Form("mp4"), consent: bool = Form(False),
                   speed: float = Form(1), lip_offset_ms: int = Form(0)):
        return cloud.start(store, dataset=dataset, text=text, name=name, format=format,
                           consent=consent, speed=speed, lip_offset_ms=lip_offset_ms)

    @api.post("/api/kaggle/jobs/{key}/resume")
    def kaggle_resume(key: str):
        return cloud.resume(store, key)

    @api.post("/api/jobs")
    def create_job(engine: str = Form(...), format: str = Form(...), name: str = Form(""),
                   profile: str = Form(""), text: str = Form(""), speed: float = Form(1),
                   lip_sync: bool = Form(False), swap: bool = Form(False), vs_id: str = Form(""),
                   recording: UploadFile | None = None, saved_audio: str = Form(""), clip: UploadFile | None = None,
                   background: UploadFile | None = None, portrait: UploadFile | None = None,
                   consent: bool = Form(False), lip_offset_ms: int = Form(0)):
        return workflow.start(store, engine=engine, format=format, name=name, profile=profile, text=text,
                              speed=speed, lip_sync=lip_sync, swap=swap, vs_id=vs_id, recording=recording,
                              clip=clip, background=background, portrait=portrait, consent=consent,
                              saved_audio=saved_audio, lip_offset_ms=lip_offset_ms)

    @api.get("/api/jobs/{key}")
    def get_job(key: str):
        with store.lock:
            return read(safe(store.jobs, key))

    @api.get("/api/jobs/{key}/file")
    def job_file(key: str, download: bool = False):
        job = get_job(key)
        path = output_path(store.jobs / key, job)
        title = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in job["name"])
        return FileResponse(path, filename=f"{title}{path.suffix}" if download else None)

    @api.delete("/api/jobs/{key}")
    def delete_job(key: str):
        with store.lock:
            if key in (store.active, store.audio_source):
                raise HTTPException(409, "Bu nəticədən hazırda istifadə olunur. Emalın bitməsini gözləyin.")
            shutil.rmtree(safe(store.jobs, key))
        return {"ok": True}

    @api.post("/api/jobs/{key}/cancel")
    def cancel_job(key: str):
        with store.lock:
            safe(store.jobs, key)
            if key != store.active:
                raise HTTPException(409, "Emal artıq bitib.")
            store.stop.set()
        return {"ok": True}

    api.mount("/static", StaticFiles(directory=STATIC), name="static")
    return api
