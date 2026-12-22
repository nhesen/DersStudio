"""Build a single, self-contained execution request for a live Kaggle kernel."""
import json
from pathlib import Path
import re

from .kaggle_runner import validate
from .notebook import INTERACTIVE


# Only fixed protocol markers leave this wrapper. A lesson's text and filenames
# must never be interpolated into status strings or exception messages.
_LIVE = '''
def _ders_live(request, job_id):
    phase = "profile"

    def progress(stage):
        nonlocal phase
        print("DERS:" + stage, flush=True)
        if stage == "prepare":
            phase = "gpu"
            if not shutil.which("nvidia-smi") or not subprocess.run(
                    ["nvidia-smi", "-L"], capture_output=True, check=True, timeout=30).stdout.strip():
                raise RuntimeError()
            phase = "install"
        else:
            phase = "render"

    print("DERS:start", flush=True)
    try:
        path = ders(request["text"], request["format"], request["speed"], request["lip_offset_ms"],
                    job_id=job_id, progress=progress)
        size = path.stat().st_size
    except FileExistsError:
        print("DERS:error:render", flush=True)
    except SetupError as exc:
        print(f"DERS:error:install:{exc.stage}:{exc.reason}", flush=True)
    except Exception:
        print("DERS:error:" + phase, flush=True)
    else:
        print("DERS:done:" + str(size), flush=True)
'''


def lesson_code(request: dict, job_id: str) -> str:
    """Use the notebook's cached runtime, passing only validated lesson fields."""
    validate(request)
    if request["format"] == "wav" and request["lip_offset_ms"]:
        raise ValueError("Dodaq vaxtı yalnız MP4 üçündür.")
    if not isinstance(job_id, str) or not re.fullmatch("[a-f0-9]{32}", job_id):
        raise ValueError("Dərs nömrəsi düzgün deyil.")
    runner = Path(__file__).with_name("kaggle_runner.py").read_text(encoding="utf-8")
    payload = json.dumps({k: request[k] for k in ("text", "format", "speed", "lip_offset_ms")})
    return runner + "\n" + INTERACTIVE + _LIVE + f"\n_ders_live(json.loads({payload!r}), {job_id!r})\n"
