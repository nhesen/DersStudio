"""Local UI and same-origin HTTP interface."""
import shutil
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import external, media, video, voice, workflow
from .storage import Store, home, records, safe, read, write, allocate

STATIC = Path(__file__).resolve().parents[1] / "static"


def error(message, status=400):
    return JSONResponse({"detail": message}, status_code=status)


def create_app(data_dir: Path | None = None) -> FastAPI:
    store = Store(data_dir or home())
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifetime(app):
        yield
        store.stop.set()
        if store.thread and store.thread.is_alive():
            store.thread.join(timeout=10)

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
            return dict(token=token, profiles=profiles, jobs=records(store.jobs), active=store.active, tools=tools)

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
        if asset not in {"reference", "video", "portrait"} or not p.get(asset):
            raise HTTPException(404, "Fayl tapılmadı.")
        path = (folder / p[asset]).resolve()
        if path.parent != folder or not path.is_file():
            raise HTTPException(404, "Fayl tapılmadı.")
        return FileResponse(path)

    @api.delete("/api/profiles/{key}")
    def delete_profile(key: str):
        with store.lock:
            if store.active:
                raise HTTPException(409, "Emal tamamlanana qədər profili silmək olmaz.")
            shutil.rmtree(safe(store.profiles, key))
        return {"ok": True}

    @api.post("/api/jobs")
    def create_job(engine: str = Form(...), format: str = Form(...), name: str = Form(""),
                   profile: str = Form(""), text: str = Form(""), speed: float = Form(1),
                   lip_sync: bool = Form(False), swap: bool = Form(False), vs_id: str = Form(""),
                   recording: UploadFile | None = None, clip: UploadFile | None = None,
                   background: UploadFile | None = None, portrait: UploadFile | None = None,
                   consent: bool = Form(False)):
        return workflow.start(store, engine=engine, format=format, name=name, profile=profile, text=text,
                              speed=speed, lip_sync=lip_sync, swap=swap, vs_id=vs_id, recording=recording,
                              clip=clip, background=background, portrait=portrait, consent=consent)

    @api.get("/api/jobs/{key}")
    def get_job(key: str):
        with store.lock:
            return read(safe(store.jobs, key))

    @api.get("/api/jobs/{key}/file")
    def job_file(key: str, download: bool = False):
        job = get_job(key)
        if job["status"] != "done" or job["format"] not in ("mp4", "wav", "mp3"):
            raise HTTPException(404, "Fayl hazır deyil.")
        path = store.jobs / key / ("output." + job["format"])
        if not path.is_file() or path.is_symlink():
            raise HTTPException(404, "Fayl tapılmadı.")
        title = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in job["name"])
        return FileResponse(path, filename=f"{title}{path.suffix}" if download else None)

    @api.delete("/api/jobs/{key}")
    def delete_job(key: str):
        with store.lock:
            if key == store.active:
                raise HTTPException(409, "Emal davam edir.")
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
