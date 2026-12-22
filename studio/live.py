"""One interactive Kaggle kernel per local studio, with no durable credential."""
import re

from fastapi import HTTPException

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
            connection.open()
        except InvalidSession as exc:
            raise HTTPException(400, str(exc)) from None
        except Exception:
            raise HTTPException(400, _CHECK) from None
        with store.lock:
            store.live = connection
            return status(store)
    finally:
        with store.lock:
            store.connecting = False


def disconnect(store):
    with store.lock:
        if store.connecting or store.active:
            raise HTTPException(409, "Əvvəlcə cari əməliyyatın bitməsini gözləyin.")
        connection, store.live = store.live, None
    if connection:
        # If tracking was stopped, leave an ongoing render alone.
        try:
            connection.check_idle()
            connection.close()
        except Exception:
            pass
    return status(store)


def render(store, job, request, target, update):
    failed = ""
    size = None

    def receive(line):
        nonlocal failed, size
        if line in _PHASE:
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
        session.execute(lesson_code(request, job["id"]), receive, stopped)
        if failed:
            raise LiveError(failed)
        if not size:
            raise LiveError("Kaggle nəticəni təsdiqləmədi. Təkrar göndərməzdən əvvəl Output bölməsinə baxın.")
        update("Nəticə canlı sessiyadan endirilir.")
        session.download(f'DersStudio_{job["id"]}.{job["format"]}', target, size, stopped)
    except ConnectionLost as exc:
        # Never replay a lesson. The remote kernel might still be rendering.
        with store.lock:
            store.live = None
        raise LiveError(str(exc)) from None
    except TrackingStopped:
        return
    except SessionError as exc:
        raise LiveError(str(exc)) from None
