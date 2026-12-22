"""Private, version-pinned Kaggle jobs. The local app never handles a raw API key."""
from contextlib import contextmanager
from datetime import timedelta
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


class KaggleError(RuntimeError):
    """A message safe for the local UI, without SDK diagnostics or signed URLs."""


_LOGIN = "Kaggle hesabına daxil olun və bağlantını yenidən yoxlayın."
_USER = r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}"
_SLUG = r"dersstudio-[a-f0-9]{8,64}"
_DATASET = re.compile(rf"({_USER})/([a-z0-9][a-z0-9_-]{{0,99}})")
_REF = re.compile(rf"({_USER})/({_SLUG})/([1-9][0-9]*)")


@contextmanager
def _guard(message):
    try:
        yield
    except KaggleError:
        raise
    except SystemExit:
        # The CLI's authenticate() exits when no credentials are configured.
        raise KaggleError(_LOGIN) from None
    except Exception as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        if code == 401:
            message = _LOGIN
        elif code == 429:
            message = "Kaggle sorğu limitinə çatıb. Bir qədər sonra yenidən sınayın."
        raise KaggleError(message) from None


def _connect():
    # Import on demand. A fresh instance sees a login completed since the last
    # request and lets the SDK refresh OAuth credentials during long renders.
    with _guard("Kaggle modulu yüklənmədi. Kaggle paketini yenidən quraşdırın."):
        from kaggle.api.kaggle_api_extended import KaggleApi
    with _guard(_LOGIN):
        api = KaggleApi()
        api.authenticate()
        username = api.get_config_value(api.CONFIG_NAME_USER)
        if not isinstance(username, str) or not re.fullmatch(_USER, username):
            raise KaggleError(_LOGIN)
        return api, username.lower()


def _reference(value, section):
    """Accept either an owner/slug or a Kaggle URL. Never visit a returned URL."""
    parsed = urlsplit(value)
    if parsed.netloc and parsed.hostname not in {"kaggle.com", "www.kaggle.com"}:
        return ""
    return parsed.path.strip("/").removeprefix(section + "/").lower()


def _job_api(ref):
    match = _REF.fullmatch(ref)
    if not match:
        raise KaggleError("Kaggle tapşırığının ünvanı və ya versiyası yanlışdır.")
    api, owner = _connect()
    if match[1] != owner:
        raise KaggleError("Tapşırığı başladan Kaggle hesabına daxil olun.")
    return api


def _check_dataset(api, owner, slug):
    # dataset_status() exposes readiness, but only get_dataset() exposes privacy.
    from kagglesdk.datasets.types.dataset_api_service import ApiGetDatasetRequest

    request = ApiGetDatasetRequest()
    request.owner_slug, request.dataset_slug = owner, slug
    with api.build_kaggle_client() as client:
        data = client.datasets.dataset_api_client.get_dataset(request)
    if data.is_private is not True:
        raise KaggleError("Müəllim profilini Kaggle-da Private edin.")
    if data.ref and _reference(data.ref, "datasets") != f"{owner}/{slug}":
        raise KaggleError("Kaggle başqa profil qaytardı. Dataset ünvanını yoxlayın.")


class KaggleClient:
    def account(self) -> dict:
        api, username = _connect()
        remaining = None
        with _guard("Kaggle hesabı təsdiqlənmədi. İnternet bağlantısını və girişi yoxlayın."):
            try:
                quota = getattr(api.quota_view(), "gpu_quota", None)
            except Exception as exc:
                if getattr(getattr(exc, "response", None), "status_code", None) == 401:
                    raise
                # Some accounts cannot read quota. Validate with another
                # authenticated endpoint instead of trusting cached credentials.
                api.kernels_list(mine=True, page_size=1)
                quota = None
            total = getattr(quota, "total_time_allowed", None)
            used = getattr(quota, "time_used", None)
            if isinstance(total, timedelta) and isinstance(used, timedelta):
                remaining = max(0.0, (total - used).total_seconds() / 3600)
        result = {"username": username, "remaining_hours": remaining}
        # Only offer the signed-in user's own private DərsStudio candidates.
        # The submit preflight verifies the selected dataset again.
        try:
            candidates = api.dataset_list(mine=True, search="DersStudio")
            refs = {_reference(d.ref, "datasets") for d in candidates or []
                    if d and d.is_private is True and isinstance(d.ref, str)}
            matches = sorted(ref for ref in refs if _DATASET.fullmatch(ref) and ref.startswith(username + "/"))
            if matches:
                result["datasets"] = matches
        except Exception:
            # Users can always enter their own exact link.
            pass
        return result

    def submit(self, dataset: str, slug: str, script: str) -> str:
        match = _DATASET.fullmatch(dataset)
        if not match:
            raise KaggleError("Dataset ünvanını istifadəçi/profil formasında yazın.")
        if not re.fullmatch(_SLUG, slug) or not script.strip():
            raise KaggleError("Kaggle tapşırığının adı və ya kodu yanlışdır.")
        api, owner = _connect()
        if match[1] != owner:
            raise KaggleError("Şəxsi profil daxil olduğunuz Kaggle hesabına aid olmalıdır.")
        with _guard("Profil tapılmadı. Kaggle datasetinin ünvanını və giriş icazəsini yoxlayın."):
            _check_dataset(api, owner, match[2])

        ref = f"{owner}/{slug}"
        suffix = slug.removeprefix("dersstudio-")
        metadata = {
            "id": ref, "title": f"DersStudio {suffix}", "code_file": "run.py",
            "language": "python", "kernel_type": "script", "dataset_sources": [dataset],
            "is_private": True, "enable_gpu": True, "enable_internet": True,
        }
        with _guard("Kaggle tapşırığı göndərilmədi. GPU kvotasını və hesabı yoxlayın."):
            # Kaggle updates an existing kernel if its slug is reused.
            existing = api.kernels_list(mine=True, search=suffix)
            if any(job and _reference(job.ref, "code") == ref for job in existing or []):
                raise KaggleError("Bu tapşırıq artıq mövcuddur. Yeni tapşırıq başladın.")
            with TemporaryDirectory() as folder:
                path = Path(folder)
                (path / "kernel-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
                (path / "run.py").write_text(script, encoding="utf-8")
                result = api.kernels_push(folder, timeout="7200", acc="NvidiaTeslaT4")
            if not result or result.error:
                raise KaggleError("Kaggle tapşırığı qəbul etmədi. GPU kvotasını və hesabı yoxlayın.")
            if result.invalid_dataset_sources:
                raise KaggleError("Kaggle profili qoşa bilmədi. Dataset ünvanını yoxlayın.")
            # Do not follow a returned URL or silently poll a different revision.
            returned = _reference(result.ref or result.url, "code")
            if returned != ref or result.version_number != 1:
                raise KaggleError("Kaggle tapşırığının ünvanı və ya versiyası uyğun gəlmir.")
            return f"{ref}/{result.version_number}"

    def status(self, ref: str) -> str:
        api = _job_api(ref)
        with _guard("Kaggle tapşırığının vəziyyətini yoxlamaq mümkün olmadı."):
            value = api.kernels_status(ref).status
            state = str(value).rsplit(".", 1)[-1].lower()
            if state == "new_script":
                return "queued"
            if state in {"cancel_requested", "cancel_acknowledged", "canceled", "cancelled"}:
                return "cancelled"
            if state in {"queued", "running", "complete", "error"}:
                return state
            raise KaggleError("Kaggle naməlum tapşırıq vəziyyəti qaytardı.")

    def download(self, ref: str, target: Path) -> None:
        suffix = target.suffix.lower()
        if suffix not in {".mp4", ".wav"}:
            raise KaggleError("Yalnız MP4 və WAV nəticələri dəstəklənir.")
        api = _job_api(ref)
        with _guard("Nəticəni Kaggle-dan endirmək mümkün olmadı."):
            target.parent.mkdir(parents=True, exist_ok=True)
            # Even with a filter the SDK also writes a log. Keep it out of
            # results and replace the destination only after a complete download.
            with TemporaryDirectory(dir=target.parent) as folder:
                name = "result" + suffix
                api.kernels_output(ref, path=folder, file_pattern=rf"\A{re.escape(name)}\Z", quiet=True)
                source = Path(folder, name)
                if source.is_symlink() or not source.is_file():
                    raise KaggleError("Kaggle nəticə faylını qaytarmadı.")
                with source.open("rb") as stream:
                    head = stream.read(12)
                if suffix == ".wav":
                    valid = head[:4] == b"RIFF" and head[8:] == b"WAVE"
                else:
                    valid = head[4:8] == b"ftyp"
                if not valid or source.stat().st_size <= 12:
                    raise KaggleError("Endirilmiş media faylı boşdur və ya formatı yanlışdır.")
                source.replace(target)
