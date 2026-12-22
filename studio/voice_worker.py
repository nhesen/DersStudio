"""One synthesis job per process. See voice.py for the stdin and stdout protocol."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile

_MODELS = {
    "localdoc": "LocalDoc/omnivoice-azerbaijani",
    "omnivoice": "k2-fsa/OmniVoice",
}


def _emit(**event):
    print("DERS:" + json.dumps(event), flush=True)


def _cuda_oom(exc):
    if os.environ.get("DERS_LOW_VRAM") != "1" or os.environ.get("DERS_VOICE_CPU") == "1":
        return False
    message = str(exc).lower()
    return type(exc).__name__ == "OutOfMemoryError" or ("cuda" in message and "out of memory" in message)


def _load_model(omni, name, device, dtype, offload_codec):
    # OmniVoice 0.2.1 encodes and decodes on audio_tokenizer.device. Load on
    # the host first so the codec never contributes to peak VRAM, even on startup.
    model = omni.from_pretrained(name, device_map="cpu" if offload_codec else device,
                                 dtype=dtype, load_asr=False).eval()
    if offload_codec:
        codec = model.audio_tokenizer
        model.audio_tokenizer = None
        try:
            model.to(device)
        finally:
            model.audio_tokenizer = codec
    return model


def _prompt(model, source: Path, transcript: str, model_name: str):
    """Keep tokens in the same private folder as the recording, never in a pickle."""
    from omnivoice import VoiceClonePrompt
    from omnivoice.utils.text import add_punctuation
    from safetensors import SafetensorError
    from safetensors.torch import load_file, save_file
    import torch

    transcript = add_punctuation(transcript)
    digest = hashlib.sha256(json.dumps([model_name, transcript]).encode())
    digest.update(source.read_bytes())
    cache = source.parent / ("prompt-" + digest.hexdigest() + ".safetensors")
    if cache.is_file() and not cache.is_symlink() and cache.stat().st_size < 2_000_000:
        try:
            tensors = load_file(str(cache), device="cpu")
            tokens, rms = tensors["tokens"], tensors["rms"].item()
            if (tokens.ndim == 2 and tokens.shape[0] == model.config.num_audio_codebook
                    and tokens.shape[1] > 0 and 0.0001 <= rms <= 1):
                return VoiceClonePrompt(ref_audio_tokens=tokens, ref_text=transcript, ref_rms=rms)
        except (SafetensorError, KeyError, OSError, RuntimeError, ValueError):
            pass  # Re-encode if a previous cache is incomplete or invalid.
    prompt = model.create_voice_clone_prompt(ref_audio=str(source), ref_text=transcript)
    if not math.isfinite(prompt.ref_rms) or prompt.ref_rms < 0.0001:
        raise ValueError("Silent reference")
    try:
        with tempfile.TemporaryDirectory(dir=source.parent) as staging:
            temp = Path(staging) / "prompt.safetensors"
            save_file({"tokens": prompt.ref_audio_tokens.detach().cpu().contiguous(),
                       "rms": torch.tensor(float(prompt.ref_rms))}, str(temp))
            temp.replace(cache)
    except (OSError, SafetensorError):
        pass  # Read-only profiles can still synthesize.
    return prompt


def _synthesize(job):
    _emit(fraction=0.01, message="Səs modulu başladılır")
    os.environ.update(HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1", GRADIO_ANALYTICS_ENABLED="False")
    bundled = Path(__file__).resolve().parents[1] / ".tools" / "localdoc"
    override = os.environ.get("DERS_LOCALDOC_MODEL")
    if job["engine"] == "localdoc" and ((not override and (bundled / ".complete").is_file()) or
                                       (override and (Path(override) / "audio_tokenizer").is_dir())):
        os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    try:
        import numpy as np
        import soundfile as sf
        import torch
        from omnivoice import OmniVoice
    except (ImportError, OSError, RuntimeError):
        _emit(error="Səs modulu açıla bilmədi. PyTorch və requirements-voice.txt paketlərini yoxlayın.")
        return
    low_vram = os.environ.get("DERS_LOW_VRAM") == "1"
    if low_vram and os.environ.get("DERS_VOICE_CPU") == "1":
        device = "cpu"
    elif low_vram and not torch.cuda.is_available():
        _emit(error="Səs üçün CUDA açılmadı. NVIDIA sürücüsünü yoxlayıb RTX_Sina.cmd ilə təkrar sınayın.")
        return
    else:
        device = "cuda:0" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    offload_codec = low_vram and device == "cuda:0"
    dtype = torch.float32 if device == "cpu" else torch.float16
    engine = job["engine"]
    cached = engine == "localdoc" and (bundled / ".complete").is_file()
    name = os.environ.get(f"DERS_{engine.upper()}_MODEL") or (str(bundled) if cached else _MODELS[engine])
    placement = f"{device}, səs kodeki CPU-da" if offload_codec else device
    _emit(fraction=0.05, message=f"Səs modeli açılır ({placement}).")
    try:
        model = _load_model(OmniVoice, name, device, dtype, offload_codec)
    except (torch.OutOfMemoryError, MemoryError):
        raise
    except Exception as exc:
        if _cuda_oom(exc):
            raise
        _emit(error="Səs modeli yüklənmədi. İnterneti, boş yaddaşı və model qovluğunu yoxlayın.")
        return

    with torch.inference_mode():
        _emit(fraction=0.15, message="Səs profili hazırlanır")
        try:
            prompt = _prompt(model, Path(job["reference"]), job["transcript"], name)
        except ValueError:
            _emit(error="Səs nümunəsi oxunmadı. Sakit otaqda aydın danışaraq təkrar yazın.")
            return
        chunks = job["chunks"]
        with sf.SoundFile(job["output"], mode="w", samplerate=model.sampling_rate,
                          channels=1, format="WAV", subtype="PCM_16") as wav:
            for i, part in enumerate(chunks):
                _emit(fraction=0.2 + 0.79 * i / len(chunks),
                      message=f"Səsləndirilir · {i + 1}/{len(chunks)}")
                audio = model.generate(text=part, language="az", voice_clone_prompt=prompt,
                                       speed=job["speed"], num_step=32)[0]
                if not audio.size or not np.isfinite(audio).all() or np.abs(audio).max() < 1 / 32768:
                    _emit(error=f"{i + 1}-ci hissədə səs alınmadı. Mətni və səs nümunəsini yoxlayın.")
                    return
                if wav.tell() + audio.size > 7200 * model.sampling_rate:
                    _emit(error="Səs iki saatı keçir. Mətni bir neçə dərsə bölün.")
                    return
                wav.write(np.clip(audio.reshape(-1), -1, 1))
    _emit(fraction=1, message="Səsləndirmə hazırdır")


if __name__ == "__main__":
    try:
        _synthesize(json.load(sys.stdin))
    except Exception as exc:
        # Never send paths, prompt contents or full traces to the browser.
        if _cuda_oom(exc):
            _emit(code="cuda_oom", error="Səs modeli üçün GPU yaddaşı çatmadı.")
        elif isinstance(exc, MemoryError) or "out of memory" in str(exc).lower():
            _emit(error="Səs modeli üçün kifayət qədər yaddaş yoxdur. Digər proqramları bağlayın.")
        else:
            _emit(error=f"Səsləndirmə alınmadı ({type(exc).__name__}). Modeli və səs nümunəsini yoxlayın.")
        raise SystemExit(1)
