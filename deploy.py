"""Public link on Modal, in India. It costs nothing while nobody is using it. Run: modal deploy deploy.py"""

import subprocess

import modal

PORT = 7860
image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install("pipecat-ai[sarvam,webrtc,runner]==1.19.0", "python-dotenv")
    .env({"KEEP_DAYS": "7"})
    .add_local_dir("static", "/app/static")
    .add_local_dir(".", "/app", ignore=lambda p: p.suffix != ".py" or len(p.parts) != 1)
)
app = modal.App("vasooli", image=image)


@app.function(
    cpu=1,
    memory=1536,
    region="ap-south",
    routing_region="ap-south",
    max_containers=1,  # the ledger is one SQLite file and calls live in this process
    scaledown_window=300,  # longer than the longest call, which Modal cannot see once it has started
    timeout=600,
    secrets=[modal.Secret.from_name("vasooli-sarvam")],
    volumes={"/app/data": modal.Volume.from_name("vasooli-data", create_if_missing=True)},
)
@modal.concurrent(max_inputs=100)
@modal.web_server(PORT, startup_timeout=120)
def web():
    subprocess.Popen(
        ["python", "bot.py", "-t", "webrtc", "--host", "0.0.0.0", "--port", str(PORT),
         "--ice-servers", "stun:stun.l.google.com:19302"],
        cwd="/app",
    )


@app.function(
    timeout=900,
    secrets=[modal.Secret.from_name("vasooli-sarvam")],
    volumes={"/app/data": modal.Volume.from_name("vasooli-data")},
)
def prefetch():
    """Save the fixed sentences to the server's disk. Run after changing lines: modal run deploy.py::prefetch"""
    subprocess.run(["python", "prefetch.py"], cwd="/app", check=True)
