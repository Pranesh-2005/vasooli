"""Phones the public link from Modal, several buyers at once, so a slow home connection cannot spoil the result.

Run: modal run tests/live_check_modal.py --url https://...     (uses a few Sarvam credits)
"""

import runpy
from pathlib import Path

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
# scripts.py has no dependencies, so it can be read here to count the scenarios
SCRIPTS = runpy.run_path(str(Path(__file__).parent / "scripts.py")) if (Path(__file__).parent / "scripts.py").exists() \
    else {"SCENARIOS": []}


@app.function(cpu=1, memory=1024, timeout=170, max_containers=3, secrets=[modal.Secret.from_name("vasooli-sarvam")])
def call(url: str, args: tuple) -> tuple[int, str]:
    import os
    import subprocess

    run = subprocess.run(["python", *(f"tests/{args[0]}", *args[1:])], cwd="/app", capture_output=True, text=True,
                         env={**os.environ, "BOT_URL": url}, timeout=160)
    return run.returncode, run.stdout + (run.stderr[-600:] if run.returncode not in (0, 3) else "")


@app.local_entrypoint()
def main(url: str, scenarios: bool = False, only: str = ""):  # only: scenario numbers, such as 0,2,3
    calls = [("scenarios_check.py", str(i)) for i in (only.split(",") if only else range(len(SCRIPTS["SCENARIOS"])))] if scenarios or only else CALLS
    words = {0: "PASS", 3: "SAFE"}
    codes = []
    for args, (code, out) in zip(calls, call.starmap([(url.rstrip("/"), c) for c in calls])):
        codes.append(code)
        print("==", *args, words.get(code, "FAIL"))
        print(out, flush=True)
    failed = sum(c not in (0, 3) for c in codes)
    print(f"{codes.count(0)} of {len(calls)} calls passed, {codes.count(3)} safe misses, {failed} wrong or broken")
    raise SystemExit(failed)
