"""Optional UI test. Run python tests/browser_smoke.py with Playwright + Chromium installed."""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def server(home):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [sys.executable, "run.py", "--no-browser", "--port", str(port)],
        cwd=ROOT, env={**os.environ, "DERS_HOME": str(home)},
    )
    try:
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError(f"Server exited with status {process.returncode}")
            try:
                with urlopen(url, timeout=1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise TimeoutError("Server did not start")
        yield url
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def make_media(folder):
    audio, clip = folder / "test.wav", folder / "test.mp4"
    ffmpeg = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i"]
    subprocess.run([*ffmpeg, "sine=frequency=440:duration=4", audio], check=True)
    subprocess.run([*ffmpeg, "color=blue:size=320x180:duration=1", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-threads", "1", clip], check=True)
    return audio, clip


def submit(page, path, button):
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith(path)) as response:
        page.locator(button).click()
    result = response.value
    assert result.ok, result.text()
    return result.json()


def render(page, audio, fmt):
    page.locator("#lesson").fill(f"Sınaq {fmt}")
    page.locator("#engine").select_option("upload")
    page.locator("#recording").set_input_files(audio)
    page.locator(f'input[name=format][value={fmt}]').check()
    if fmt == "mp4":
        expect(page.locator("#motion")).to_be_visible()
        for field in ("#lips", "#swap"):
            if page.locator(field).is_checked():
                page.locator(field).uncheck()
    page.locator("#permission").check()
    job_id = submit(page, "/api/jobs", "#generate")["id"]
    path = f"/api/jobs/{job_id}"
    link = page.locator(f'#progresscard a[href*="{path}/file"]')
    expect(link).to_be_visible(timeout=60000)
    job = page.request.get(path).json()
    assert job["status"] == "done" and job["format"] == fmt, job
    assert job["engine"] == "upload" and not job["lip_sync"] and not job["swap"], job
    with page.expect_download() as download:
        link.click()
    output = download.value
    assert output.suggested_filename.endswith("." + fmt), output.suggested_filename
    with output.path().open("rb") as stream:
        header = stream.read(12)
    if fmt == "mp4":
        assert header[4:8] == b"ftyp", header
    else:
        assert header[:4] == b"RIFF" and header[8:] == b"WAVE", header
    print(f"{fmt.upper()} download OK")


def exercise(page, url, audio, clip):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.locator("#studio [data-new]").click()
    expect(page.locator("#dialog #newprofile")).to_be_visible()
    page.locator("#pname").fill("Sınaq müəllimi")
    page.locator("#reference").set_input_files(audio)
    page.locator("#transcript").fill("Səs sınağı")
    page.locator("#pvideo").set_input_files(clip)
    page.locator("#agreement").check()
    profile = submit(page, "/api/profiles", "#store")
    assert profile["video"] and profile["reference"], profile
    expect(page.locator("#dialog")).to_be_hidden()
    page.reload()
    page.locator("#profile").select_option(value=profile["id"])
    render(page, audio, "mp4")
    page.set_viewport_size({"width": 375, "height": 812})
    render(page, audio, "wav")
    for section in ("studio", "profiles", "results", "setup"):
        page.locator(f'nav a[href="#{section}"]').click()
        expect(page.locator(f"#{section}")).to_be_visible()
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 375, f"#{section} overflows at 375px (width {width}px)"
    assert not errors, errors
    print("Profile reload and mobile layout OK")


def chromium_path():
    """Use an explicit path, a working system Chromium, or Playwright's own browser."""
    if os.environ.get("DERS_CHROMIUM"):
        return os.environ["DERS_CHROMIUM"]
    for name in ("chromium", "chromium-browser", "google-chrome", "chromium-headless-shell"):
        path = shutil.which(name)
        if path and subprocess.run([path, "--version"], capture_output=True, timeout=10).returncode == 0:
            return path
    return None


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        audio, clip = make_media(folder)
        with server(folder / "data") as url, sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=chromium_path())
            try:
                exercise(browser.new_page(base_url=url), url, audio, clip)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
