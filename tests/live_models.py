"""Optional local API test with real LocalDoc and FaceFusion models."""

import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]


def arguments():
    parser = argparse.ArgumentParser(
        description="LocalDoc ilə yeni mətni səsləndirir və FaceFusion ilə dodaqları uyğunlaşdırır.",
        epilog="Tam quraşdırmadan sonra .venv mühitində başladın. İlk sınaqda modellər "
               "endirilə bilər. Sınaq profili müvəqqətidir. Yalnız MP4 nəticəsi saxlanır.",
    )
    parser.add_argument("--consent", action="store_true", required=True,
                        help="Səs və görüntü mənə aiddir və ya istifadə üçün açıq icazəm var.")
    parser.add_argument("--reference", type=Path, required=True, help="3–15 saniyəlik səs nümunəsi")
    parser.add_argument("--transcript", required=True, help="Nümunədə deyilən sözlərin dəqiq mətni")
    parser.add_argument("--video", type=Path, required=True, help="Bir üzün aydın göründüyü qısa video")
    parser.add_argument("--portrait", type=Path, help="Üz dəyişimi üçün əlavə portret")
    parser.add_argument("--text", default="Salam, uşaqlar!", help="Azərbaycan dilində qısa mətn")
    parser.add_argument("--lip-offset-ms", type=int, default=0, choices=range(-200, 201, 40),
                        help="Dodaqları 40 ms addımla daha gec (+) və ya daha tez (−) hərəkət etdir")
    parser.add_argument("--output", type=Path, required=True, help="Yeni MP4 faylının yolu")
    parser.add_argument("--timeout", type=int, default=3600, help="Emal həddi, saniyə ilə (standart 3600)")
    args = parser.parse_args()
    for path in (args.reference, args.video, args.portrait):
        if path and not path.is_file():
            parser.error(f"Fayl tapılmadı — {path}")
    if args.output.suffix.lower() != ".mp4" or args.output.exists() or args.output.is_symlink():
        parser.error("--output üçün mövcud olmayan .mp4 faylı seçin.")
    if not args.text.strip() or not args.transcript.strip() or args.timeout <= 0:
        parser.error("Hər iki mətni daxil edin və müsbət vaxt həddi seçin.")
    return args


def checked(response):
    if not response.is_success:
        raise RuntimeError(response.json().get("detail", f"HTTP {response.status_code}"))
    return response


def generate(client, args):
    state = checked(client.get("/api/state")).json()
    missing = [key for key, ready in state["tools"].items() if not ready]
    if missing:
        raise RuntimeError("Quraşdırmanı yoxlayın — " + ", ".join(missing))
    client.headers["X-Ders-Token"] = state["token"]
    with ExitStack() as inputs:
        files = {}
        for key in ("reference", "video", "portrait"):
            path = getattr(args, key)
            if path:
                files[key] = (key + path.suffix.lower(), inputs.enter_context(path.open("rb")))
        profile = checked(client.post("/api/profiles", files=files, data={
            "name": "Sınaq", "transcript": args.transcript, "consent": "true",
        })).json()
    task = checked(client.post("/api/jobs", data={
        "profile": profile["id"], "engine": "localdoc", "text": args.text, "format": "mp4",
        "lip_sync": "true", "lip_offset_ms": args.lip_offset_ms,
        "swap": "true" if args.portrait else "false", "consent": "true",
    })).json()
    url = "/api/jobs/" + task["id"]
    deadline = time.monotonic() + args.timeout
    previous = None
    while True:
        job = checked(client.get(url)).json()
        status = f"{job['progress']:3d}%  {job['message']}"
        if status != previous:
            print(status, flush=True)
            previous = status
        if job["status"] == "done":
            return checked(client.get(url + "/file")).content
        if job["status"] != "running":
            raise RuntimeError(job["message"])
        if time.monotonic() >= deadline:
            client.post(url + "/cancel")
            raise RuntimeError("Emal vaxtı bitdi. Daha çox vaxt üçün --timeout verin.")
        time.sleep(1)


def main():
    args = arguments()
    sys.path.insert(0, str(ROOT))
    from fastapi.testclient import TestClient
    from studio.app import create_app

    bundled = ROOT / ".tools" / "ffmpeg" / "bin"
    if os.name == "nt" and bundled.is_dir():
        os.environ["PATH"] = str(bundled) + os.pathsep + os.environ.get("PATH", "")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="dersstudio-test-") as folder:
        result = Path(folder) / "result.mp4"
        with TestClient(create_app(Path(folder)), base_url="http://127.0.0.1") as client:
            result.write_bytes(generate(client, args))
        # Decode both streams completely before publishing a result.
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(result),
            "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-",
        ], check=True, timeout=300)
        with result.open("rb") as src, args.output.open("xb") as dest:
            shutil.copyfileobj(src, dest)
    print(f"Səs və video oxundu — {args.output}")
    print("Səsin bənzərliyini və dodaq hərəkətlərini videoya baxaraq yoxlayın.")


if __name__ == "__main__":
    try:
        main()
    except ImportError as exc:
        sys.exit(f"Tətbiqin .venv mühitini və tam quraşdırmanı yoxlayın. {exc}")
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Sınaq alınmadı. {exc}")
    except KeyboardInterrupt:
        sys.exit(130)
