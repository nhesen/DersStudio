"""One interactive Kaggle kernel per local studio, with no durable credential."""
import re
import time

from fastapi import HTTPException

from . import media
from .jupyter import ConnectionLost, InvalidSession, Session, SessionError, TrackingStopped
from .kaggle_runner import SETUP_STAGES, SETUP_TIPS, SetupError
from .live_runner import lesson_code

_PHASE = {
    "DERS:start": "Kaggle-da qoşulmuş müəllim profili yoxlanılır.",
    "DERS:prepare": "CUDA və modellər hazırlanır. İlk quraşdırma vaxt apara bilər.",
    "DERS:render": "Canlı GPU sessiyasında dərs hazırlanır.",
}
_ERRORS = {
    "DERS:error:profile": ("Kaggle-da Add Input ilə bir şəxsi DərsStudio profili qoşun. "
                           "Səs nümunəsini və MP4 üçün avatar videosunu yoxlayın."),
    "DERS:error:gpu": "GPU tapılmadı. Kaggle-da GPU T4 x2 seçib yenidən qoşulun.",
    "DERS:error:install": "Kaggle mühiti hazırlanmadı. Sessiyanın aktivliyini və internet bağlantısını yoxlayın.",
    "DERS:error:render": "Emal alınmadı. Profil fayllarını və GPU yaddaşını yoxlayın.",
}
_CHECK = "Sessiyaya qoşulmaq alınmadı. Kaggle-da sessiyanı başladın və yeni VSCode Compatible URL-i köçürün."
_POLL = 8
_RETRIES = (2, 4, 8)
_MISSING = ("Bu dərsin faylı qoşulmuş sessiyada tapılmadı. Emal davam edirsə, bir az sonra yenidən yoxlayın. "
            "Kaggle-da əvvəlki sessiyanın Output bölməsinə də baxın. Dərs təkrar göndərilmədi.")


class LiveError(RuntimeError):
    pass


def status(store):
    with store.lock:
        return {"connected": store.live is not None, "gpu": store.live.gpu if store.live else ""}


def connect(store, url):
    with store.lock:
        if store.connecting or store.live:
            raise HTTPException(409, "Əvvəlcə mövcud bağlantını ayırın.")
        store.connecting = True
    try:
        try:
            connection = Session(url)
            if not store.live_hint or not connection.reattach(store.live_hint):
                connection.open()
        except InvalidSession as exc:
            raise HTTPException(400, str(exc)) from None
        except Exception:
            raise HTTPException(400, _CHECK) from None
        with store.lock:
            store.live = connection
            store.live_hint = None
            return status(store)
    finally:
        with store.lock:
            store.connecting = False


def disconnect(store):
    with store.lock:
        if store.connecting or store.active:
            raise HTTPException(409, "Əvvəlcə cari əməliyyatın bitməsini gözləyin.")
        connection, store.live = store.live, None
        store.live_hint = None
    if connection:
        # If tracking was stopped, leave an ongoing render alone.
        try:
            connection.check_idle()
            connection.close()
        except Exception:
            pass
    return status(store)


def _lost(store, session):
    with store.lock:
        if store.live is session:
            store.live_hint = session.detach()
            store.live = None


def _fetch_existing(store, job, target, update):
    """No kernel execution. A previous client might have exposed a partial copy."""
    name = f'DersStudio_{job["id"]}.{job["format"]}'
    update("Kaggle-da bu dərsin hazır faylı axtarılır.")
    if not store.live.recover_file(name, target, store.stop.is_set):
        raise LiveError(_MISSING)
    update("Endirilmiş dərsin bütövlüyü yoxlanılır.")
    maps = ["-map", "0:a:0"] + (["-map", "0:v:0"] if job["format"] == "mp4" else [])
    try:
        media.run_ff(["ffmpeg", "-nostdin", "-v", "error", "-xerror", *media.INPUT,
                      "-i", str(target), *maps, "-f", "null", "-"],
                     cancelled=store.stop.is_set, timeout=900)
    except RuntimeError:
        raise LiveError("Fayl tam oxunmadı. Kaggle-da emal bitdikdən sonra nəticəni yenidən yoxlayın.") from None


def recover(store, job, target, update):
    """Explicitly retrieve an existing result, including jobs from older releases."""
    session = store.live
    try:
        _fetch_existing(store, job, target, update)
    except ConnectionLost as exc:
        _lost(store, session)
        raise LiveError(str(exc)) from None
    except SessionError as exc:
        raise LiveError(str(exc)) from None
    except TrackingStopped:
        return


def _follow(store, job, target, update, size, deadline):
    """A dropped channel can leave an active kernel. Retry only read operations."""
    session = store.live
    attempts = 0
    busy = False
    update("Canlı bağlantı kəsildi. Eyni iş yoxlanılır. Dərs təkrar göndərilmir.")
    while not store.stop.is_set():
        if time.monotonic() >= deadline:
            raise LiveError("İzləmə vaxtı bitdi. Nəticələr bölməsində “Nəticəni yoxla” seçin.")
        try:
            if size is not None:
                session.download(f'DersStudio_{job["id"]}.{job["format"]}', target, size, store.stop.is_set)
                return
            try:
                session.check_idle()
            except SessionError:
                if not busy:
                    update("Kaggle-da emal davam edir. Hazır olan kimi fayl endiriləcək.")
                busy, attempts = True, 0
                store.stop.wait(_POLL)
                continue
            _fetch_existing(store, job, target, update)
            return
        except ConnectionLost:
            if attempts >= len(_RETRIES):
                raise
            busy = False
            update("Kaggle ilə əlaqə yoxlanılır. Dərs təkrar göndərilmir.")
            store.stop.wait(_RETRIES[attempts])
            attempts += 1


def render(store, job, request, target, update):
    failed = ""
    size = None
    acknowledged = False
    deadline = time.monotonic() + 7200

    def receive(line):
        nonlocal failed, size, acknowledged
        if line in _PHASE:
            acknowledged = True
            update(_PHASE[line])
        elif line in _ERRORS:
            failed = _ERRORS[line]
        elif match := re.fullmatch(r"DERS:stage:([a-z_]+)", line):
            if match[1] in SETUP_STAGES:
                update(SETUP_STAGES[match[1]] if match[1] == "ready" else "Hazırlanır • " + SETUP_STAGES[match[1]])
        elif match := re.fullmatch(r"DERS:model:(voice_weights|face_weights):([1-9][0-9]?)/([1-9][0-9]?)"
                                   r"(?::((?:100|[1-9]?[0-9])%))?", line):
            if int(match[2]) <= int(match[3]):
                percent = f" • {match[4]}" if match[4] else ""
                update(f"{SETUP_STAGES[match[1]]} • {match[2]}/{match[3]}{percent}")
        elif line.startswith("DERS:error:install:"):
            stage, _, reason = line.removeprefix("DERS:error:install:").partition(":")
            failed = _ERRORS["DERS:error:install"]
            if reason in SETUP_TIPS and (stage in SETUP_STAGES or stage == "install" and reason != "unknown"):
                failed = str(SetupError(stage, reason))
        elif match := re.fullmatch(r"DERS:done:([0-9]{1,10})", line):
            size = int(match[1])

    session = store.live
    stopped = store.stop.is_set
    try:
        session.check_idle()
        if stopped():
            raise TrackingStopped()
        try:
            session.execute(lesson_code(request, job["id"]), receive, stopped)
        except ConnectionLost:
            if failed:
                raise LiveError(failed) from None
            if not acknowledged and size is None:
                raise
            return _follow(store, job, target, update, size, deadline)
        if failed:
            raise LiveError(failed)
        if not size:
            raise LiveError("Kaggle nəticəni təsdiqləmədi. Təkrar göndərməzdən əvvəl Output bölməsinə baxın.")
        update("Nəticə canlı sessiyadan endirilir.")
        try:
            session.download(f'DersStudio_{job["id"]}.{job["format"]}', target, size, stopped)
        except ConnectionLost:
            return _follow(store, job, target, update, size, deadline)
    except ConnectionLost as exc:
        _lost(store, session)
        raise LiveError(str(exc)) from None
    except TrackingStopped:
        return
    except SessionError as exc:
        raise LiveError(str(exc)) from None
