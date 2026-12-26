"""Opens the call and ledger pages in Chromium on Modal with a fake microphone and a dummy key.

Checks connect, a clean end when Sarvam rejects the key, and what the ledger shows. No real key is sent. Run: modal run tests/page_check_modal.py
"""

import modal

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install("pipecat-ai[sarvam,webrtc,runner]==1.19.0", "python-dotenv", "playwright")
    .run_commands("playwright install --with-deps chromium")
    .add_local_file("tests/page_check_modal.py", "/root/page_check_modal.py")
    .add_local_dir("static", "/app/static")
    .add_local_dir(".", "/app", ignore=lambda p: p.suffix != ".py" or len(p.parts) != 1)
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
            page.wait_for_function("seen.includes('Connected')", timeout=20000)
            page.wait_for_function("document.getElementById('call').textContent === 'Start call'", timeout=30000)
            visitor = page.evaluate("localStorage.visitor")
            seed = """
import sys, ledger
who = sys.argv[1]
ledger.start('demo-1', who, 'ST-104', 'en-IN'); ledger.record('demo-1', 'promise', 20000, '2027-01-01', (1.0, 2.0))
ledger.finish('demo-1', [{'t': 0, 'who': 'ai', 'text': 'Is that correct?'}, {'t': 1, 'who': 'buyer', 'text': '<b>Yes</b>'}])
ledger.save_audio('demo-1', bytes(24000 * 2 * 3), 24000, 1)
ledger.start('demo-2', 'someone-else', 'ST-104', 'en-IN'); ledger.record('demo-2', 'dispute', None, None, (0.0, 1.0))
"""
            subprocess.run(["python", "-c", seed, visitor], cwd="/app", check=True)
            page.goto("http://localhost:7860/ledger")
            page.wait_for_selector("article")
            page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
            shot = page.screenshot()
            text = page.inner_text("#list")
            result = {
                "js_errors": errors, "titles": page.locator("article h2").all_inner_texts(),
                "text_is_escaped": "<b>Yes</b>" in text,
                "audio": page.evaluate("fetch(document.querySelector('audio').src).then(r => r.status)"),
            }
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
    # the rejected call shows as unclear, the seeded promise is right, and the other visitor's call is hidden
    ok = (sorted(result["titles"]) == ["Promised to pay ₹20,000 by Friday, 1 January 2027",
                                       "Unclear: owner should check"]
          and result["text_is_escaped"] and result["audio"] == 200 and not result["js_errors"])
    if not ok:
        print(log)
        raise SystemExit(1)
