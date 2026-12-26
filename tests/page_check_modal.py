"""Opens the call page in Chromium on Modal with a fake microphone and a dummy key.

Checks connect, error message and hang up. No real key is sent. Run: modal run tests/page_check_modal.py
"""

import modal

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install("pipecat-ai[sarvam,webrtc,runner]==1.19.0", "python-dotenv", "playwright")
    .run_commands("playwright install --with-deps chromium")
    .add_local_file("bot.py", "/app/bot.py")
    .add_local_dir("static", "/app/static")
)
app = modal.App("vasooli-page-check", image=image)


@app.function(cpu=2, memory=2048, timeout=150, max_containers=1)
def check():
    import os
    import subprocess
    import time
    import urllib.request

    from playwright.sync_api import sync_playwright

    env = {**os.environ, "SARVAM_API_KEY": "dummy"}
    with open("/tmp/bot.log", "w") as log:
        server = subprocess.Popen(["python", "bot.py", "-t", "webrtc"], cwd="/app", env=env, stdout=log, stderr=log)
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen("http://localhost:7860/call", timeout=1)
                break
            except OSError:
                time.sleep(1)
        with sync_playwright() as p:
            browser = p.chromium.launch(
                args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"]
            )
            page = browser.new_page(viewport={"width": 390, "height": 800})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:7860/call")
            page.evaluate("""() => { window.seen = [];
                new MutationObserver(() => seen.push(status.textContent)).observe(
                    document.getElementById('status'), {childList: true}); }""".replace("status.text", "document.getElementById('status').text"))
            page.click("#call")
            page.wait_for_function("document.getElementById('call').textContent === 'Hang up'", timeout=20000)
            page.wait_for_timeout(6000)
            shot = page.screenshot()
            if page.inner_text("#call") == "Hang up":
                page.click("#call")
            result = {"statuses": page.evaluate("seen"), "button_after": page.inner_text("#call"), "js_errors": errors}
            browser.close()
        return result, shot, open("/tmp/bot.log").read()[-1500:]
    finally:
        server.terminate()


@app.local_entrypoint()
def main(out: str = "page.png"):
    result, shot, log = check.remote()
    print(result)
    with open(out, "wb") as f:
        f.write(shot)
    ok = "Connected" in result["statuses"] and result["button_after"] == "Start call" and not result["js_errors"]
    if not ok:
        print(log)
        raise SystemExit(1)
