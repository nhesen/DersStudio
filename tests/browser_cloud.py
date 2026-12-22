"""Local test of the cloud editor and job monitor in Chromium, with no network."""
import json
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from browser_smoke import chromium_path, server, submit


def exercise_live(page, state):
    secret = "https://example.invalid/?token=private-live-fixture"
    connections = []
    submissions = []
    recoveries = []
    key = "c" * 32
    job = dict(id=key, name="Canlı dərs", status="running", engine="kaggle_live",
               created=2, progress=0, format="mp4", message="Səs hazırlanır")

    def connect(route):
        connections.append(route.request.post_data_buffer)
        if len(connections) == 1:
            return route.fulfill(status=400, json={"detail": "Sessiya açılmadı."})
        state["live"] = {"connected": True, "gpu": "Tesla T4"}
        route.fulfill(json=state["live"])

    def disconnect(route):
        assert not route.request.post_data_buffer
        state["live"] = {"connected": False, "gpu": ""}
        route.fulfill(json=state["live"])

    def run(route):
        submissions.append(route.request.post_data_buffer)
        state["active"] = key
        state["jobs"].insert(0, job)
        route.fulfill(json={"id": key})

    def cancel(route):
        state["active"] = None
        job.update(status="stopped", message="İzləmə dayandı.")
        route.fulfill(json={"ok": True})

    def recover(route):
        recoveries.append(route.request.method)
        assert not route.request.post_data_buffer
        job.update(status="done", progress=100, message="Hazırdır", size=18883, duration=1.5)
        route.fulfill(json={"id": key})

    page.route("**/api/kaggle/live/connect", connect)
    page.route("**/api/kaggle/live/disconnect", disconnect)
    page.route("**/api/kaggle/live/jobs", run)
    page.route("**/api/jobs/" + key, lambda route: route.fulfill(json=job))
    page.route("**/api/jobs/" + key + "/cancel", cancel)
    page.route("**/api/kaggle/jobs/" + key + "/resume", recover)
    page.locator('nav [href="#studio"]').click()
    page.locator("#permission").check()
    page.locator("#liveMode").check()
    expect(page.locator("#permission")).not_to_be_checked()
    expect(page.locator("#cloudDataset")).to_be_hidden()
    expect(page.locator("#notebookPanel")).to_be_hidden()
    expect(page.locator("#generate")).to_be_disabled()
    field = page.locator("#liveUrl")
    expect(field).to_have_attribute("type", "password")
    expect(field).to_have_attribute("autocomplete", "off")
    field.fill(secret)
    field.press("Enter")
    expect(page.locator("#liveError")).to_have_text("Sessiya açılmadı.")
    expect(field).to_have_value("")
    page.set_viewport_size({"width": 320, "height": 820})
    assert page.evaluate("document.documentElement.scrollWidth") <= 320
    field.fill(secret)
    submit(page, "/api/kaggle/live/connect", "#liveConnect")
    expect(field).to_have_value("")
    expect(page.locator("#liveGpu")).to_contain_text("Tesla T4")
    expect(page.locator("#liveError")).to_be_hidden()
    expect(page.locator("#gpuState")).to_have_text("Canlı sessiya")
    assert len(connections) == 2 and all(secret.encode() in body and
        body.count(b'Content-Disposition: form-data;') == 1 for body in connections)
    assert "private-live-fixture" not in page.content() + page.evaluate("JSON.stringify([localStorage,sessionStorage])")

    # A page reload can read connection status without receiving the URL.
    page.reload()
    expect(page.locator("#liveMode")).to_be_checked()
    expect(page.locator("#liveGpu")).to_contain_text("Tesla T4")
    page.locator("#lesson").fill("Canlı dərs")
    page.locator("#script").fill("  ")
    page.locator("#cloudOffset").select_option("80")
    page.locator("#speed").press("ArrowLeft")
    page.locator("#permission").check()
    page.locator("#generate").click()
    expect(page.locator("#toast")).to_contain_text("Dərs mətnini")
    page.locator("#script").fill("Salam, uşaqlar!")
    page.locator("#permission").uncheck()
    expect(page.locator("#permission:invalid")).to_have_count(1)
    page.locator("#generate").click()
    assert submissions == []
    page.locator("#permission").check()
    submit(page, "/api/kaggle/live/jobs", "#generate")
    assert len(submissions) == 1
    body = submissions[0]
    for name, value in {"name": "Canlı dərs", "text": "Salam, uşaqlar!", "format": "mp4",
                        "speed": "0.95", "lip_offset_ms": "80", "consent": "true"}.items():
        assert f'name="{name}"\r\n\r\n{value}\r\n'.encode() in body
    assert body.count(b'Content-Disposition: form-data;') == 6
    assert secret.encode() not in body and b"teacher/private-profile" not in body
    expect(page.locator("#progresscard")).to_contain_text("İzləməni dayandır")
    expect(page.locator("#progresscard")).to_contain_text("yalnız izləməni dayandırır")
    expect(page.locator("#progresscard [data-resume]")).to_have_count(0)
    expect(page.locator("#progresscard progress:indeterminate")).to_have_count(1)
    expect(page.locator("#progresscard")).not_to_contain_text("0%")
    job.update(message="LocalDoc model faylları • 3/8 • 47%")
    expect(page.locator("#progresscard")).to_contain_text("3/8 • 47%", timeout=7000)
    assert page.evaluate("document.documentElement.scrollWidth") <= 320
    expect(page.locator("#liveDisconnect")).to_be_disabled()
    submit(page, "/api/jobs/" + key + "/cancel", "#progresscard [data-stop]")
    expect(page.locator("#progresscard")).to_contain_text("İzləmə dayandı.", timeout=7000)
    expect(page.locator("#progresscard [data-resume]")).to_have_text("Nəticəni yoxla")
    expect(page.locator("#progresscard a")).to_have_count(0)
    expect(page.locator("#permission")).not_to_be_checked()
    submit(page, "/api/kaggle/live/disconnect", "#liveDisconnect")
    expect(field).to_be_visible()
    expect(page.locator("#generate")).to_be_disabled()
    page.locator('[name=kaggleMode][value=batch]').check()
    expect(page.locator("#cloudDataset")).to_have_value("teacher/private-profile")
    expect(page.locator("#exportNotebook")).to_be_visible()

    # A disconnected live job in Results can be checked without resending the text.
    job.update(status="error", message="Canlı bağlantı kəsildi.")
    page.locator("nav [href='#setup']").click()
    page.locator("#refresh").click()
    expect(page.locator("#toast")).to_contain_text("Yoxlama bitdi.")
    page.locator("nav [href='#results']").click()
    page.locator("#filter").fill("")
    card = page.locator("#job-" + key)
    expect(card).to_contain_text("Canlı bağlantı kəsildi.")
    expect(card).to_contain_text("eyni Kaggle sessiyasında")
    card.locator("[data-resume]").click()
    expect(page.locator("#liveMode")).to_be_checked()
    expect(field).to_be_focused()
    expect(field).to_be_in_viewport()
    expect(page.locator("#toast")).to_contain_text("Eyni Kaggle sessiyasının")
    assert recoveries == [] and len(submissions) == 1
    field.fill(secret)
    submit(page, "/api/kaggle/live/connect", "#liveConnect")
    expect(page.locator("#progresscard [data-resume]")).to_be_focused()
    assert recoveries == []
    submit(page, "/api/kaggle/jobs/" + key + "/resume", "#progresscard [data-resume]")
    expect(page.locator("#progresscard a[download]")).to_have_attribute("href", f"/api/jobs/{key}/file?download=true")
    expect(page.locator("#progresscard [data-resume]")).to_have_count(0)
    assert recoveries == ["POST"] and len(submissions) == 1
    submit(page, "/api/kaggle/live/disconnect", "#liveDisconnect")
    page.locator('[name=kaggleMode][value=batch]').check()


def exercise(page, url):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    expect(page.locator("#recent button")).to_have_count(3)
    expect(page.locator(".hero")).to_have_css("display", "flex")
    # The local server and assets are real. Kaggle account, session and job responses are simulated.
    page.route("**/api/kaggle/account", lambda route: route.fulfill(
        json={"username": "teacher", "remaining_hours": 3.0, "datasets": ["teacher/private-profile"]}))
    page.locator("#checkHome").click()
    expect(page.locator("#connection")).to_have_text("Qoşulub")
    page.locator(".heroActions a").click()
    expect(page.locator("#quota")).to_contain_text("3.0")
    expect(page.locator("#dataset")).to_have_value("teacher/private-profile")
    page.locator("#dataset").fill("https://www.kaggle.com/code/teacher/example")
    page.locator("#profileSettings button").click()
    expect(page.locator("#saved")).to_contain_text("dataset linkini")
    page.locator("#privateProfiles").select_option("teacher/private-profile")
    page.locator("#profileSettings button").click()
    page.reload()
    page.locator('#gpuSettings [data-mode="mp4"]').click()
    expect(page.locator('[name=kaggleMode][value=batch]')).to_be_checked()
    expect(page.locator("#cloudDataset")).to_have_value("teacher/private-profile")
    expect(page.locator("#localPanel")).to_be_hidden()
    expect(page.locator("#cloudOffset")).to_be_visible()
    page.locator("#cloudOffset").select_option("-40")
    page.locator("#sample").click()
    expect(page.locator("#script")).to_have_value("Salam, əziz tələbələr!")
    expect(page.locator("#permission:invalid")).to_have_count(1)
    page.locator("#lesson").fill("Mətn sınağı")
    page.locator("#speed").press("ArrowRight")
    expect(page.locator("#speed")).to_have_value("1.05")
    with page.expect_request("**/api/kaggle/notebook") as export, page.expect_download() as downloaded:
        page.locator("#exportNotebook").click()
    assert export.value.method == "POST"
    body = export.value.post_data_buffer
    for field, value in {"text": "Salam, əziz tələbələr!", "format": "mp4",
                         "speed": "1.05", "lip_offset_ms": "-40"}.items():
        assert f'name="{field}"\r\n\r\n{value}\r\n'.encode() in body
    assert body.count(b'Content-Disposition: form-data;') == 4
    assert downloaded.value.suggested_filename.endswith(".ipynb")
    data = downloaded.value.path().read_text(encoding="utf-8")
    notebook = json.loads(data)
    assert notebook["nbformat"] == 4 and any(cell["cell_type"] == "code" for cell in notebook["cells"])
    assert "teacher/private-profile" not in data and "Mətn sınağı" not in data
    expect(page.locator("#notebookGuide ol")).to_be_visible()
    expect(page.locator("#permission")).not_to_be_checked()
    state = page.request.get("/api/state").json()
    assert state["jobs"] == [] and state["active"] is None
    page.locator("#permission").check()
    key = "e" * 32
    job = dict(id=key, name="Mətn sınağı", status="running", engine="kaggle", created=1,
               progress=0, format="mp4", message="Kaggle növbəsindədir.", remote=f"teacher/dersstudio-{key}/1")
    state.update(jobs=[job], active=key)
    submitted = []

    def send(route):
        submitted.append(route.request.post_data_buffer)
        route.fulfill(json={"id": key})

    page.route("**/api/kaggle/jobs", send)
    page.route("**/api/state", lambda route: route.fulfill(json=state))
    page.route("**/api/jobs/" + key, lambda route: route.fulfill(json=job))
    submit(page, "/api/kaggle/jobs", "#generate")
    expect(page.locator("#progresscard")).to_contain_text("İzləməni dayandır")
    expect(page.locator("#exportNotebook")).to_be_visible()
    expect(page.locator("#exportNotebook")).to_be_enabled()
    expect(page.locator("#cloudOffset")).to_have_value("-40")
    assert len(submitted) == 1
    body = submitted[0]
    assert b'teacher/private-profile' in body and b'\r\n-40\r\n' in body
    assert "Salam, əziz tələbələr!".encode() in body and b'filename=' not in body
    assert b'name="profile"' not in body and b'name="clip"' not in body
    state.update(active=None)
    job.update(status="stopped", message="Dayandı")
    page.locator('nav [href="#results"]').click()
    expect(page.locator("#jobList [data-resume]")).to_be_visible(timeout=7000)
    page.route("**/api/kaggle/jobs/*/resume", lambda route: route.fulfill(json={"id": key}))
    job.update(status="done", progress=100, message="Hazırdır", size=18883, duration=1.5)
    page.locator("#jobList [data-resume]").click()
    expect(page.locator("#jobList a[download]")).to_have_attribute("href", f"/api/jobs/{key}/file?download=true")
    assert len(submitted) == 1
    page.locator("#search").click()
    page.locator("#filter").fill("xyz")
    expect(page.locator("#noMatch")).to_be_visible()
    page.locator("#filter").fill("Mətn")
    expect(page.locator("#noMatch")).to_be_hidden()
    exercise_live(page, state)
    assert len(submitted) == 1
    for width in (1363, 1024, 820, 768, 393, 360, 320):
        page.set_viewport_size({"width": width, "height": 820})
        for tab in ("home", "studio", "profiles", "results", "setup"):
            page.locator(f'nav [href="#{tab}"]').click()
            expect(page.locator("#" + tab)).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth") <= width, (tab, width)
    page.locator('nav [href="#home"]').click()
    page.locator('.tiles [data-mode="wav"]').click()
    expect(page.locator("#cloudSync")).to_be_hidden()
    expect(page.locator("#permission")).not_to_be_checked()
    page.locator('[name="backend"][value="local"]').check()
    expect(page.locator("#kaggleMode")).to_be_hidden()
    expect(page.locator("#notebookPanel")).to_be_hidden()
    expect(page.locator("#localPanel")).to_be_visible()
    expect(page.locator("#cloudDataset")).to_be_hidden()
    expect(page.locator("#script")).to_have_value("Salam, uşaqlar!")
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, server(Path(tmp)) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=chromium_path())
        try:
            exercise(browser.new_page(base_url=url), url)
            print("Account, dataset, local notebook download, consent, cloud request, resume, live session, search and 35 viewport checks OK")
        finally:
            browser.close()
