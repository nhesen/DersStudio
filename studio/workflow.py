"""A single renderer keeps CPU/GPU use predictable on personal machines."""
import os
import shutil
import threading

from fastapi import HTTPException

from . import external, media, video, voice
from .storage import allocate, safe, read, write, asset_path, output_path


def check(condition, message):
    if not condition:
        raise HTTPException(400, message)


def start(store, *, name, profile, engine, text, speed, format, lip_sync, swap, vs_id,
          recording, clip, background, portrait, consent, saved_audio="", lip_offset_ms=0):
    check(consent, "Şəxsi səs və görüntüdən istifadə hüququnu təsdiqləyin.")
    check(format in {"mp3", "wav", "mp4"}, "Format yanlışdır.")
    check(engine in {"localdoc", "omnivoice", "upload", "voicestudio", "original"}, "Səs üsulunu seçin.")
    check(video.ffmpeg_ready(), "FFmpeg və ffprobe tapılmadı.")
    is_video = format == "mp4"
    check(video.valid_lip_offset(lip_offset_ms),
          "Dodaq hərəkətini −200 ilə +200 ms arasında 40 ms addımla tənzimləyin.")
    check(not lip_offset_ms or (is_video and lip_sync), "Vaxt düzəlişi üçün MP4 və dodaq sinxronunu seçin.")
    check(is_video or not (swap or lip_sync or background or clip or portrait), "Video üçün MP4 seçin.")
    check(engine != "original" or (is_video and swap), "Orijinal səs yalnız avatar dəyişimi üçündür.")
    check(engine != "original" or not lip_sync, "Orijinal səs üçün dodaq sinxronu tələb olunmur.")
    if engine not in {"upload", "original"}:
        check(0 < len(text.strip()) <= 30000, "Mətn 1-30 000 simvol olmalıdır.")
        check(.75 <= speed <= 1.25, "Sürət 0.75–1.25 arasında olmalıdır.")
    if engine == "voicestudio":
        check(0 < len(vs_id) <= 180, "VoiceStudio profilini seçin.")
    if saved_audio:
        check(engine == "upload" and is_video and recording is None,
              "Saxlanmış səs yalnız MP4 üçün ayrıca seçilə bilər.")
    elif engine == "upload":
        check(recording is not None, "Hazır səs faylını seçin.")
    with store.lock:
        if store.active:
            raise HTTPException(409, "Hazırda başqa bir dərs hazırlanır.")
        folder = safe(store.profiles, profile) if profile else None
        p = read(folder) if folder else {}
        if saved_audio:
            previous = safe(store.jobs, saved_audio)
            result = read(previous)
            check(result["format"] in ("wav", "mp3"), "Saxlanmış WAV və ya MP3 seçin.")
            recorded = output_path(previous, result)
        if engine in {"localdoc", "omnivoice"}:
            check(p.get("reference"), "Əvvəlcə səs nümunəsi olan profil yaradın.")
            asset_path(folder, p, "reference")
            check(engine != "localdoc" or not voice.localdoc_incomplete(),
                  "LocalDoc yarımçıq yüklənib. --voice ilə quraşdırmanı tamamlayın.")
            check(voice.voice_installed(), "Səs modulu hazır deyil. Quraşdırma bölməsinə keçin.")
        if is_video:
            check(clip or p.get("video"), "Çıxış üçün danışan şəxsin videosunu seçin.")
            check(not swap or portrait or p.get("portrait"), "Üz dəyişimi üçün portret seçin.")
            check(not (lip_sync or swap) or video.face_installed(),
                  "FaceFusion quraşdırılmayıb. Quraşdırma bölməsinə keçin.")
        dest, job = allocate(store.jobs)
        work = dest / "work"
        work.mkdir(mode=0o700)
        store.active = job["id"]
        store.audio_source = saved_audio or None
        store.stop.clear()

    def selected(file, key, kinds, limit):
        if file:
            return media.upload(file, work, key, kinds, limit)
        if folder and p.get(key):
            return asset_path(folder, p, key)
        return None

    try:
        source = selected(clip, "video", media.VIDEO, 1024) if is_video else None
        if engine == "original":
            check("audio" in media.probe(source)[0], "Seçilmiş videoda orijinal səs yoxdur.")
        face = selected(portrait, "portrait", media.PICTURE, 24) if swap else None
        slide = selected(background, "background", media.VIDEO | media.PICTURE, 1024) if background else None
        if not saved_audio:
            recorded = selected(recording, "audio", media.AUDIO | media.VIDEO, 512) if engine == "upload" else source
        job.update(name=name.strip()[:90] or "Adsız dərs", profile=p.get("name", ""), profile_id=profile, format=format,
                   status="running", engine=engine, progress=0, message="Hazırlanır", duration=0,
                   lip_sync=lip_sync, lip_offset_ms=lip_offset_ms, swap=swap)
        write(dest, job)
        store.thread = threading.Thread(target=_render, args=(store, job, dest, work, folder, p,
                                         text, speed, vs_id, source, face, slide, recorded), daemon=True)
        store.thread.start()
        return {"id": job["id"]}
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        with store.lock:
            store.active = store.audio_source = None
        raise


def _render(store, job, dest, work, folder, p, text, speed, vs_id, source, face, slide, recorded):
    engine, fmt = job["engine"], job["format"]
    stopped = store.stop.is_set
    out = work / f"output.{fmt}"

    def update(ratio, message):
        if stopped():
            raise RuntimeError("Dayandırıldı.")
        with store.lock:
            job.update(progress=max(job["progress"], min(99, round(ratio * 100))), message=message[:240])
            write(dest, job)

    try:
        audio = work / "narration.wav"
        weight = .48 if fmt == "mp4" else .90
        update(.02, "Səs hazırlanır")
        if engine in {"upload", "original"}:
            media.wav(recorded, audio, cancelled=stopped)
        else:
            kwargs = dict(text=text.strip(), speed=speed, output=audio,
                          progress=lambda r, msg: update(.02 + r * (weight - .02), msg), cancelled=stopped)
            if engine == "voicestudio":
                external.synthesize(voice_id=vs_id, **kwargs)
            else:
                voice.synthesize(engine=engine, reference=asset_path(folder, p, "reference"),
                                 transcript=p["transcript"], **kwargs)
        update(weight, "Səs yoxlanılır")
        streams, duration = media.probe(audio)
        if "audio" not in streams or duration < .1:
            raise RuntimeError("Səsləndirmə alınmadı.")
        if fmt == "mp4":
            video.render(video=source, audio=audio, output=out, portrait=face, background=slide,
                         lip_sync=job["lip_sync"], lip_offset_ms=job["lip_offset_ms"], cancelled=stopped,
                         progress=lambda r, msg: update(weight + r * (.96 - weight), msg))
        elif fmt == "mp3":
            media.mp3(audio, out, stopped)
        else:
            audio.replace(out)
        update(.98, "Nəticə yoxlanılır")
        streams, length = media.probe(out)
        if ("audio" not in streams or (fmt == "mp4" and "video" not in streams)
                or abs(length - duration) > .8):
            raise RuntimeError("Faylda görüntü və ya səs natamamdır.")
        with store.lock:
            if stopped():
                raise RuntimeError("Dayandırıldı.")
            out.replace(dest / out.name)
            job.update(status="done", message="Hazırdır", duration=round(length, 2),
                       size=(dest / out.name).stat().st_size, progress=100)
    except Exception as exc:
        message = str(exc)[:360] if isinstance(exc, RuntimeError) else "Emal alınmadı. Media faylını və quraşdırmanı yoxlayın."
        if stopped():
            job.update(status="stopped", message="Dayandırıldı.")
        else:
            job.update(status="error", message=message)
            if os.environ.get("DERS_DEBUG") == "1":
                import traceback
                traceback.print_exc()
    finally:
        shutil.rmtree(work, ignore_errors=True)
        with store.lock:
            try:
                write(dest, job)
            finally:
                store.active = store.audio_source = None
