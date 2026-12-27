"""Bulbul speech, one whole sentence at a time. A line that did not arrive complete is never spoken."""

import asyncio
import base64
import hashlib
import io
import os
from pathlib import Path

import aiohttp
import av

RATE = 24000
WAITS = (2.5, 3, 5)  # seconds per try: a stalled request is dropped early and asked again
FIXED = Path(__file__).parent / "data" / "voice"
_cache: dict[tuple[str, str], bytes] = {}


def decode(opus: bytes) -> bytes:
    """Opus is a fifth of the size of raw audio, which matters on a slow connection."""
    to_pcm = av.AudioResampler("s16", "mono", RATE)
    with av.open(io.BytesIO(opus)) as f:
        frames = [out for frame in f.decode(audio=0) for out in to_pcm.resample(frame)]
    return b"".join(f.to_ndarray().tobytes() for f in frames + to_pcm.resample(None))


def _load(file: Path) -> bytes | None:
    return file.read_bytes() if file.exists() else None


def _keep(file: Path, pcm: bytes):
    FIXED.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix(f".{os.getpid()}-{id(pcm)}")
    part.write_bytes(pcm)
    part.replace(file)  # never leaves a half-written line behind


async def speech(http: aiohttp.ClientSession, code: str, voice: str, text: str, fixed: bool = False) -> bytes:
    """16-bit mono PCM for the full text, or an error. `fixed` lines are kept on disk for later calls."""
    file = FIXED / (hashlib.sha256(f"{voice}|{text}".encode()).hexdigest() + ".pcm")
    # Disk work runs in a thread: a slow disk must never freeze the sound of the calls in progress.
    if fixed and (voice, text) not in _cache and (kept := await asyncio.to_thread(_load, file)):
        _cache[voice, text] = kept
    if (voice, text) in _cache:
        return _cache[voice, text]
    for wait in WAITS:
        try:
            async with http.post(
                "https://api.sarvam.ai/text-to-speech",
                headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]},
                json={"text": text, "target_language_code": code, "model": "bulbul:v4-flash", "speaker": voice,
                      "speech_sample_rate": RATE, "output_audio_codec": "opus"},
                timeout=aiohttp.ClientTimeout(total=wait),
            ) as r:
                r.raise_for_status()
                pcm = decode(base64.b64decode((await r.json())["audios"][0]))
            if len(pcm) < RATE:  # under half a second is not a sentence
                raise ValueError("speech too short")
            break
        except (aiohttp.ClientError, av.FFmpegError, TimeoutError, ValueError, KeyError, IndexError):
            if wait == WAITS[-1]:
                raise
            await asyncio.sleep(0.1)
    if len(_cache) >= 500:  # ponytail: drop everything when full, use an LRU if calls ever overlap a lot
        _cache.clear()
    _cache[voice, text] = pcm
    if fixed:
        await asyncio.to_thread(_keep, file, pcm)
    return pcm
