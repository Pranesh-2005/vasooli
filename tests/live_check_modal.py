"""Phones the public link from Modal, several buyers at once, so a slow home connection cannot spoil the result.

Run: modal run tests/live_check_modal.py --url https://...     (uses a few Sarvam credits)
"""

import modal

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install("pipecat-ai[sarvam,webrtc,runner]==1.19.0", "python-dotenv")
    .add_local_dir("static", "/app/static")
    .add_local_dir("tests", "/app/tests", ignore=lambda p: p.suffix != ".py")
    .add_local_dir(".", "/app", ignore=lambda p: p.suffix != ".py" or len(p.parts) != 1)
)
app = modal.App("vasooli-live-check", image=image)
CALLS = [("invoice_check.py", "hi-IN"), ("invoice_check.py", "ta-IN"), ("invoice_check.py", "en-IN"),
         ("voice_check.py", "hi-IN", "talkover"), ("voice_check.py", "ta-IN", "dispute"),
         ("voice_check.py", "en-IN", "dispute")]


@app.function(cpu=1, memory=1024, timeout=170, max_containers=3, secrets=[modal.Secret.from_name("vasooli-sarvam")])
def call(url: str, args: tuple) -> tuple[bool, str]:
    import os
    import subprocess

    run = subprocess.run(["python", *(f"tests/{args[0]}", *args[1:])], cwd="/app", capture_output=True, text=True,
                         env={**os.environ, "BOT_URL": url}, timeout=160)
    return run.returncode == 0, run.stdout + (run.stderr[-600:] if run.returncode else "")


@app.local_entrypoint()
def main(url: str):
    passed = 0
    for args, (ok, out) in zip(CALLS, call.starmap([(url.rstrip("/"), c) for c in CALLS])):
        passed += ok
        print("==", *args, "PASS" if ok else "FAIL", out, sep="\n" if not ok else " ")
    print(f"{passed} of {len(CALLS)} calls passed")
    raise SystemExit(passed != len(CALLS))
