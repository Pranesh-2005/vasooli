"""Phones a running bot as a simulated buyer and measures what the caller hears.

Usage: python tests/voice_check.py [language ...]     (needs `python bot.py` running)
"""

import asyncio
import base64
import fractions
import json
import os
import sys
import time
from pathlib import Path

import aiohttp
import numpy as np
from aiortc import MediaStreamTrack, RTCPeerConnection, RTCSessionDescription
from av import AudioFrame
from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")
URL = os.environ.get("BOT_URL", "http://localhost:7860")
RATE, CHUNK, LOUD = 16000, 320, 300
BUYER = {
    "hi-IN": ("shubh_hi_customer", "हाँ जी, मैं रवि बोल रहा हूँ।", "एक मिनट, सुनिए। मैं बीस हज़ार रुपये अगले शुक्रवार को दे दूँगा।"),
    "ta-IN": ("arun_ta_customer", "ஆமா, நான் ரவி தான் பேசுறேன்.", "ஒரு நிமிஷம், கேளுங்க. நான் இருபதாயிரம் ரூபாய் அடுத்த வெள்ளிக்கிழமை கொடுக்கிறேன்."),
    "en-IN": ("shubh_en_recovery", "Yes, this is Ravi speaking.", "One minute, listen. I will pay twenty thousand rupees next Friday."),
}


class Mic(MediaStreamTrack):
    """Sends silence, or whatever speech is queued, in real time."""

    kind = "audio"

    def __init__(self):
        super().__init__()
        self.speech, self.n, self.t0, self.ended_at = np.zeros(0, np.int16), 0, None, None

    async def recv(self):
        self.t0 = self.t0 or time.monotonic()
        await asyncio.sleep(max(0, self.t0 + self.n * CHUNK / RATE - time.monotonic()))
        chunk, had = self.speech[:CHUNK], len(self.speech) > 0
        self.speech = self.speech[CHUNK:]
        if had and not len(self.speech):
            self.ended_at = time.monotonic()
        frame = AudioFrame.from_ndarray(
            np.pad(chunk, (0, CHUNK - len(chunk))).reshape(1, -1), format="s16", layout="mono"
        )
        frame.sample_rate, frame.pts, frame.time_base = RATE, self.n * CHUNK, fractions.Fraction(1, RATE)
        self.n += 1
        return frame


async def speech(http, code, voice, text):
    async with http.post(
        "https://api.sarvam.ai/text-to-speech",
        headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]},
        json={"text": text, "target_language_code": code, "model": "bulbul:v4-flash", "speaker": voice,
              "speech_sample_rate": RATE, "output_audio_codec": "linear16"},
    ) as r:
        r.raise_for_status()
        raw = base64.b64decode((await r.json())["audios"][0])
    if raw[:4] == b"RIFF":
        raw = raw[raw.index(b"data") + 8 :]
    pcm = np.frombuffer(raw[: len(raw) // 2 * 2], np.int16)
    loud = np.flatnonzero(np.abs(pcm.astype(int)) > LOUD)
    return pcm[loud[0] : loud[-1] + 1]  # exact speech, so delay is measured from the last sound


async def call(code):
    voice, hello, promise = BUYER[code]
    result, log, heard = {"language": code}, [], {"last": 0.0}
    mic, pc = Mic(), RTCPeerConnection()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as http:
        hello, promise = await asyncio.gather(speech(http, code, voice, hello), speech(http, code, voice, promise))

        @pc.on("track")
        def on_track(track):
            async def listen():
                while True:
                    try:
                        frame = await track.recv()
                    except Exception:
                        return
                    if np.sqrt(np.mean(frame.to_ndarray().astype(float) ** 2)) > LOUD:
                        heard["last"] = time.monotonic()

            heard["task"] = asyncio.create_task(listen())

        channel = pc.createDataChannel("chat")
        channel.on("message", lambda m: log.append(json.loads(m)))
        pc.addTrack(mic)
        await pc.setLocalDescription(await pc.createOffer())
        offer = {"sdp": pc.localDescription.sdp, "type": pc.localDescription.type, "request_data": {"language": code}}
        async with http.post(f"{URL}/api/offer", json=offer) as r:
            r.raise_for_status()
            answer = await r.json()
        await pc.setRemoteDescription(RTCSessionDescription(answer["sdp"], answer["type"]))

    async def ping():
        while True:
            if channel.readyState == "open":
                channel.send("ping")
            await asyncio.sleep(1)

    async def bot_starts(after, limit=12):
        while heard["last"] <= after:
            if time.monotonic() - after > limit:
                raise TimeoutError("bot stayed silent")
            await asyncio.sleep(0.01)
        return heard["last"]

    async def bot_quiet(gap):
        while time.monotonic() - heard["last"] < gap:
            await asyncio.sleep(0.01)
        return heard["last"]

    async def say(pcm):
        mic.ended_at, mic.speech = None, pcm
        while mic.ended_at is None:
            await asyncio.sleep(0.01)
        return mic.ended_at

    pinger = asyncio.create_task(ping())
    try:
        await bot_starts(time.monotonic())
        await bot_quiet(1.2)
        ended = await say(hello)
        started = await bot_starts(ended)
        result["reply_1_s"] = round(started - ended, 2)
        await asyncio.sleep(1)  # bot is mid-sentence: talk over it
        talking, began = asyncio.create_task(say(promise)), time.monotonic()
        result["bot_was_talking"] = began - heard["last"] < 0.4
        result["stops_after_interrupt_s"] = round(await bot_quiet(0.5) - began, 2)
        ended = await talking
        result["reply_2_s"] = round(await bot_starts(ended) - ended, 2)
        await bot_quiet(1.2)
        await asyncio.sleep(0.5)
    except TimeoutError as e:
        result["FAILED"] = str(e)
    finally:
        pinger.cancel()
        await pc.close()
    result["log"] = log
    return result


async def main():
    codes = sys.argv[1:] or list(BUYER)
    results = await asyncio.gather(
        *(asyncio.wait_for(call(code), 55) for code in codes), return_exceptions=True
    )
    ok = True
    for code, r in zip(codes, results):
        if isinstance(r, BaseException):
            ok = False
            print(f"\n{code}: FAILED {r!r}")
            continue
        log = r.pop("log")
        ok &= "FAILED" not in r and not any(m["type"] == "error" for m in log)
        print("\n" + json.dumps(r))
        for m in log:
            print("  ", f"{m['who']}: {m['text']}" if m["type"] == "text" else m)
    sys.exit(not ok)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
