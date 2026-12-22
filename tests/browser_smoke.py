"""Run python tests/browser_smoke.py with Playwright + Chromium. Uses synthetic camera and mic."""
import json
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


def save_profile(page, name):
    page.locator("#pname").fill(name)
    expect(page.locator("#transcript:invalid")).to_have_count(1)
    page.locator("#transcript").fill("Səs sınağı")
    expect(page.locator("#agreement:invalid")).to_have_count(1)
    page.locator("#agreement").check()
    profile = submit(page, "/api/profiles", "#store")
    assert profile["video"] and profile["reference"], profile
    expect(page.locator("#dialog")).to_be_hidden()
    expect(page.locator("#profile")).to_have_value(profile["id"])
    return profile


def capture_profile(page):
    # Chromium uses synthetic devices. Cancelling must discard the in-flight recording.
    page.locator("#studio [data-new]").click()
    page.locator("#record").click()
    expect(page.locator("#record")).to_contain_text("Dayandır", timeout=10000)
    expect(page.locator("#store")).to_be_disabled()
    page.locator("#close").click()
    page.locator("#studio [data-new]").click()
    expect(page.locator("#reference")).to_have_value("")
    page.locator("#extract").check()
    expect(page.locator("#reference")).to_be_disabled()
    expect(page.locator("#pvideo:invalid")).to_have_count(1)
    page.locator("#film").click()
    expect(page.locator("#pplayer")).to_be_visible(timeout=10000)
    expect(page.locator("#extract")).to_be_disabled()
    # With voice extraction enabled, recording stops at 10s, within the 15s reference limit.
    expect(page.locator("#pvideo")).not_to_have_value("", timeout=20000)
    expect(page.locator("#store")).to_be_enabled()
    recorded = save_profile(page, "Videodan səs")
    assert 8 <= recorded["duration"] <= 15, recorded
    print("Microphone cancellation, camera recording and voice extraction OK")
    return recorded["id"]


def check_lip_timing(page, mp4, wav):
    timing = page.get_by_label("Dodaq hərəkətlərinin vaxtı")
    expect(timing).to_be_hidden()
    mp4.check()
    page.locator("#lips").check()
    expect(timing).to_be_visible()
    expect(timing).to_have_value("0")
    assert timing.locator("option").evaluate_all("opts => opts.map(o => +o.value)") == list(range(-200, 201, 40))

    # Capture the submitted form without running a real model or downloading weights.
    endpoint = "**/api/jobs"
    page.route(endpoint, lambda route: route.fulfill(status=400, json={"detail": "Sınaq"}))
    try:
        page.locator("#permission").check()
        for offset in ("-40", "80"):
            timing.select_option(offset)
            with page.expect_response(lambda r: r.url.endswith("/api/jobs") and r.request.method == "POST") as sent:
                page.locator("#generate").click()
            body = sent.value.request.post_data_buffer
            assert b'name="lip_offset_ms"\r\n\r\n' + offset.encode() + b"\r\n" in body
    finally:
        page.unroute(endpoint)
    page.locator("#lips").uncheck()
    expect(timing).to_be_hidden()
    expect(timing).to_be_disabled()
    page.locator("#lips").check()
    expect(timing).to_have_value("0")
    timing.select_option("200")
    wav.check()
    expect(timing).to_be_hidden()
    expect(timing).to_have_value("0")
    mp4.check()
    print("Automatic timing, earlier/later lip offsets and resets OK")


def check_editor(page, profile_id, clip, portrait):
    script = "İşıq necə yayılır?"
    page.locator("#import").set_input_files({
        "name": "İşıq.txt", "mimeType": "text/plain", "buffer": script.encode(),
    })
    expect(page.locator("#words")).to_have_text("3 söz")
    mp4 = page.locator('input[name=format][value=mp4]')
    wav = page.locator('input[name=format][value=wav]')
    check_lip_timing(page, mp4, wav)
    page.locator("#swap").check()
    wav.check()
    page.locator("#engine").select_option("original")
    expect(mp4).to_be_checked()
    expect(wav).to_be_disabled()
    expect(page.locator("#lips")).not_to_be_checked()
    expect(page.locator("#lipOffset")).to_be_hidden()
    expect(page.locator("#swap")).to_be_checked()

    # A teacher's temporary overrides and consent must not follow a different profile.
    page.locator("#clip").set_input_files(clip)
    page.locator("#portrait").set_input_files(portrait)
    page.locator("#permission").check()
    page.locator("#profile").select_option(profile_id)
    for field in ("#clip", "#portrait"):
        expect(page.locator(field)).to_have_value("")
    expect(page.locator("#permission:invalid")).to_have_count(1)
    expect(page.locator("#previewclip")).to_have_attribute("src", f"/api/profiles/{profile_id}/video")
    expect(page.locator("#refAudio")).to_have_attribute("src", f"/api/profiles/{profile_id}/reference")

    page.locator("#engine").select_option("localdoc")
    expect(page.locator("#script")).to_have_value(script)
    expect(wav).to_be_checked()
    mp4.check()
    expect(page.locator("#lips")).to_be_checked()
    expect(page.locator("#swap")).to_be_checked()
    page.locator("#lipOffset").select_option("-200")
    page.locator("#clip").set_input_files(clip)
    expect(page.locator("#lipOffset")).to_have_value("0")
    page.locator('[data-clear="clip"]').click()
    expect(page.locator("#previewclip")).to_have_attribute("src", f"/api/profiles/{profile_id}/video")
    print("Text import, profile isolation and mode changes OK")


def download_file(page, link, filename):
    with page.expect_download() as download:
        link.click()
    output = download.value
    assert output.suggested_filename == filename, output.suggested_filename
    return output.path()


def render(page, audio, fmt):
    page.locator("#engine").select_option("upload")
    page.locator("#recording").set_input_files(audio)
    page.locator(f'input[name=format][value={fmt}]').check()
    return submit_lesson(page, fmt, f"Sınaq {fmt}")


def submit_lesson(page, fmt, title):
    page.locator("#lesson").fill(title)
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
    assert job["profile"] == "Sınaq müəllimi" and abs(job["duration"] - 4) < .15, job
    file = download_file(page, link, f"{title}.{fmt}")
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=format_name:stream=codec_type",
        "-of", "json", file,
    ]))
    assert fmt in info["format"]["format_name"].split(","), info
    expected = {"audio", "video"} if fmt == "mp4" else {"audio"}
    assert {s["codec_type"] for s in info["streams"]} == expected, info
    print(f"{fmt.upper()} download OK")
    return job_id, file


def reuse_audio(page, teacher, other, mp3_id, wav_id):
    page.locator('nav a[href="#results"]').click()
    page.locator(f'#jobList [data-reuse="{mp3_id}"]').click()
    expect(page.locator("#track")).to_have_attribute("src", f"/api/jobs/{mp3_id}/file")
    expect(page.locator("#savedAudio")).to_contain_text("Sınaq mp3")
    page.locator('[data-clear="recording"]').click()
    expect(page.locator("#recording:invalid")).to_have_count(1)
    expect(page.locator("#track")).to_be_hidden()
    expect(page.locator("#savedAudio")).to_be_hidden()

    # Starting with another teacher must restore the source teacher and require new consent.
    page.locator("#profile").select_option(other)
    page.locator("#permission").check()
    page.locator('nav a[href="#results"]').click()
    page.locator(f'#jobList [data-reuse="{wav_id}"]').click()
    expect(page.locator("#studio")).to_be_visible()
    expect(page.locator("#profile")).to_have_value(teacher)
    expect(page.locator("#engine")).to_have_value("upload")
    expect(page.locator('input[name=format][value=mp4]')).to_be_checked()
    expect(page.locator("#track")).to_have_attribute("src", f"/api/jobs/{wav_id}/file")
    expect(page.locator("#savedAudio")).to_contain_text("Sınaq wav")
    expect(page.locator("#recording")).to_have_value("")
    expect(page.locator("#recording:required")).to_have_count(0)
    expect(page.locator("#permission:invalid")).to_have_count(1)
    with page.expect_request(lambda r: r.method == "POST" and r.url.endswith("/api/jobs")) as sent:
        submit_lesson(page, "mp4", "Hazır səslə dərs")
    body = sent.value.post_data_buffer
    assert b'name="saved_audio"\r\n\r\n' + wav_id.encode() in body
    assert b'name="recording"' not in body
    assert b'name="lip_offset_ms"' not in body
    print("Saved MP3 removal and WAV to MP4 reuse OK")


def remove(page, path):
    button = page.locator(f'[data-remove="{path}"]')
    page.once("dialog", lambda dialog: dialog.accept())
    button.click()
    expect(button).to_have_count(0)


def exercise(page, url, audio, clip):
    portrait = clip.with_name("portrait.png")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", clip,
                    "-frames:v", "1", "-threads", "1", portrait], check=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.locator('[data-mode="local"]').first.click()
    page.locator("#studio [data-new]").click()
    page.locator("#reference").set_input_files(audio)
    page.locator("#pvideo").set_input_files(clip)
    teacher = save_profile(page, "Sınaq müəllimi")["id"]
    other = capture_profile(page)
    check_editor(page, teacher, clip, portrait)
    page.reload()
    page.locator("#profile").select_option(teacher)
    job_id, film = render(page, audio, "mp4")
    page.set_viewport_size({"width": 375, "height": 812})
    wav_id, _ = render(page, audio, "wav")
    mp3_id, _ = render(page, audio, "mp3")
    reuse_audio(page, teacher, other, mp3_id, wav_id)
    for section in ("studio", "profiles", "results", "setup"):
        page.locator(f'nav a[href="#{section}"]').click()
        expect(page.locator(f"#{section}")).to_be_visible()
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 375, f"#{section} overflows at 375px (width {width}px)"
    page.locator('nav a[href="#profiles"]').click()
    remove(page, f"profiles/{teacher}")
    page.locator('nav a[href="#results"]').click()
    page.reload()
    link = page.locator(f'#jobList a[href*="/api/jobs/{job_id}/file"]')
    assert download_file(page, link, "Sınaq mp4.mp4").read_bytes() == film.read_bytes()
    remove(page, f"jobs/{job_id}")
    expect(page.locator("#jobList .job")).to_have_count(3)
    # An archived recording must not silently use another teacher after profile deletion.
    page.locator(f'#jobList [data-reuse="{wav_id}"]').click()
    expect(page.locator("#studio")).to_be_visible()
    expect(page.locator("#profile")).to_have_value("")
    expect(page.locator("#previewclip")).to_be_hidden()
    assert not errors, errors
    print("Profile reload, mobile layout and saved results OK")


def chromium_path():
    """Use an explicit path, a working system Chromium, or Playwright's own browser."""
    if os.environ.get("DERS_CHROMIUM"):
        return os.environ["DERS_CHROMIUM"]
    for name in ("chromium", "chromium-browser", "google-chrome", "chromium-headless-shell"):
        path = shutil.which(name)
        try:
            if path and subprocess.run([path, "--version"], capture_output=True, timeout=10).returncode == 0:
                return path
        except (OSError, subprocess.TimeoutExpired):
            continue
    return None


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        audio, clip = make_media(folder)
        with server(folder / "data") as url, sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True, executable_path=chromium_path(),
                args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
            )
            try:
                exercise(browser.new_page(base_url=url), url, audio, clip)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
