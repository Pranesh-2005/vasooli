"""Phones a running bot as a simulated buyer, then checks the ledger and listens to the saved proof.

Usage: python tests/voice_check.py hi-IN [promise|dispute|talkover]     (needs `python bot.py` running)
"""

import asyncio
import fractions
import io
import json
import os
import sys
import time
import uuid
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiohttp
import av
import numpy as np
from aiortc import MediaStreamTrack, RTCPeerConnection, RTCSessionDescription
from av import AudioFrame
from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT))
from voice import RATE as SPOKEN, speech
URL = os.environ.get("BOT_URL", "http://localhost:7860")
RATE, CHUNK, LOUD = 16000, 320, 300
BUYER = {
    "hi-IN": {
        "voice": "shubh_hi_customer", "hello": "हाँ जी, मैं रवि बोल रहा हूँ।", "yes": "हाँ जी, बिल्कुल सही है।",
        "promise": "एक मिनट, सुनिए। मैं बीस हज़ार रुपये अगले शुक्रवार को दे दूँगा।",
        "dispute": "यह बिल गलत है, पाँच बोरी चावल कम आए थे।", "reason": "पाँच बोरी कम मिली थीं, पहले वह ठीक कीजिए।",
    },
    "ta-IN": {
        "voice": "arun_ta_customer", "hello": "ஆமா, நான் ரவி தான் பேசுறேன்.", "yes": "ஆமாங்க, சரி தான்.",
        "promise": "ஒரு நிமிஷம், கேளுங்க. நான் இருபதாயிரம் ரூபாய் அடுத்த வெள்ளிக்கிழமை கொடுக்கிறேன்.",
        "dispute": "இந்த பில் தப்பு, அஞ்சு மூட்டை அரிசி குறைவா வந்துச்சு.", "reason": "அஞ்சு மூட்டை குறைவா இருந்துச்சு, முதல்ல அதை சரி பண்ணுங்க.",
    },
    "en-IN": {
        "voice": "shubh_en_recovery", "hello": "Yes, this is Ravi speaking.", "yes": "Yes, that is correct.",
        "promise": "One minute, listen. I will pay twenty thousand rupees next Friday.",
        "dispute": "This bill is wrong, five bags of rice were missing.", "reason": "Five bags were short. Please fix that first.",
    },
}
IST = timezone(timedelta(hours=5, minutes=30))


def next_friday() -> str:
    today = datetime.now(IST).date()
    return (today + timedelta((4 - today.weekday() - 1) % 7 + 1)).isoformat()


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


async def buyer_speech(http, code, voice, text):
    pcm = np.frombuffer(await speech(http, code, voice, text, fixed=True), np.int16)
    n = len(pcm) * RATE // SPOKEN  # 24 kHz to 16 kHz
    pcm = np.interp(np.arange(n) * SPOKEN / RATE, np.arange(len(pcm)), pcm).astype(np.int16)
    loud = np.flatnonzero(np.abs(pcm.astype(int)) > LOUD)
    return pcm[loud[0] : loud[-1] + 1]  # exact speech, so delay is measured from the last sound


async def connect(http, mic, request: dict, heard: dict, log: list):
    """Call the bot. Keeps heard["last"] at the time it was last audible and collects its messages in `log`."""
    pc = RTCPeerConnection()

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
    offer = {"sdp": pc.localDescription.sdp, "type": pc.localDescription.type, "request_data": request}
    async with http.post(f"{URL}/api/offer", json=offer) as r:
        r.raise_for_status()
        answer = await r.json()
    await pc.setRemoteDescription(RTCSessionDescription(answer["sdp"], answer["type"]))

    async def ping():
        while True:
            if channel.readyState == "open":
                channel.send("ping")
            await asyncio.sleep(1)

    return pc, asyncio.create_task(ping())


async def proof_text(http, code, row, visitor):
    """What Saaras hears in the saved proof clip."""
    async with http.get(f"{URL}/api/audio/{row['id']}", params={"visitor": visitor}) as r:
        r.raise_for_status()
        src = av.open(io.BytesIO(await r.read()))
    rate = src.streams.audio[0].codec_context.sample_rate
    mix = av.AudioResampler("s16", "mono", rate)
    pcm = np.concatenate([m.to_ndarray()[0] for f in src.decode(audio=0) for m in mix.resample(f)])
    pcm = pcm[int(row["proof_from"] * rate) : int(row["proof_to"] * rate)]
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(rate)
        f.writeframes(pcm.tobytes())
    form = aiohttp.FormData({"model": "saaras:v4", "mode": "transcribe", "language_code": code})
    form.add_field("file", out.getvalue(), filename="proof.wav", content_type="audio/wav")
    async with http.post("https://api.sarvam.ai/speech-to-text", data=form,
                         headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]}) as r:
        r.raise_for_status()
        return (await r.json())["transcript"]


async def call(code, scenario):
    buyer, visitor = BUYER[code], os.environ.get("VISITOR") or str(uuid.uuid4())
    invoice = os.environ.get("INVOICE")  # set by invoice_check.py to call about an uploaded bill
    result, log, heard = {"language": code, "scenario": scenario}, [], {"last": 0.0}
    mic = Mic()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as http:
        second = "dispute" if scenario == "dispute" else "promise"
        third = "reason" if scenario == "dispute" else "yes"
        hello, claim, last = await asyncio.gather(
            *(buyer_speech(http, code, buyer["voice"], buyer[k]) for k in ("hello", second, third))
        )

        request = {"invoice": invoice} if invoice else {"language": code, "visitor": visitor}
        pc, pinger = await connect(http, mic, request, heard, log)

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

    try:
        await bot_starts(time.monotonic())
        await bot_quiet(1.8)
        ended = await say(hello)
        started = await bot_starts(ended)
        result["reply_1_s"] = round(started - ended, 2)
        await asyncio.sleep(1)  # bot is mid-sentence: talk over it
        talking, began = asyncio.create_task(say(claim)), time.monotonic()
        result["bot_was_talking"] = began - heard["last"] < 0.4
        result["stops_after_interrupt_s"] = round(await bot_quiet(0.5) - began, 2)
        ended = await talking
        result["reply_2_s"] = round(await bot_starts(ended) - ended, 2)
        if scenario == "talkover":  # "yes" before the read-back is finished must not save
            await asyncio.sleep(0.8)
            cut = await say(last)
            await asyncio.sleep(0.6)  # let the cut-off line go silent
            await bot_starts(max(cut, time.monotonic()))
        await bot_quiet(1.8)
        async with aiohttp.ClientSession() as http, http.get(f"{URL}/api/ledger", params={"visitor": visitor}) as r:
            result["saved_too_early"] = bool(await r.json())
        ended = await say(last)
        result["reply_3_s"] = round(await bot_starts(ended) - ended, 2)
        await bot_quiet(1.5)
    except TimeoutError as e:
        result["FAILED"] = str(e)
    finally:
        pinger.cancel()
        await pc.close()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as http:
        for _ in range(16):
            async with http.get(f"{URL}/api/ledger", params={"visitor": visitor}) as r:
                rows = await r.json()
            if rows and rows[0]["transcript"] and rows[0]["has_audio"]:
                break
            await asyncio.sleep(0.5)
        row = rows[0] if rows else {}
        want = ("dispute", None, None) if scenario == "dispute" else ("promise", 20000, next_friday())
        got = (row.get("kind"), row.get("amount"), row.get("due"))
        result["ledger"], result["ledger_ok"] = got, got == want
        async with http.get(f"{URL}/api/audio/{row.get('id')}", params={"visitor": str(uuid.uuid4())}) as r:
            result["private"] = r.status == 404
        if row.get("has_audio") and row.get("proof_to"):
            result["proof_clip"] = await proof_text(http, code, row, visitor)
    clip = result.get("proof_clip", "").replace(",", "")
    result["proof_ok"] = bool(clip) and (scenario == "dispute" or ("20000" in clip and "2027" in clip))
    result["log"] = log
    return result


async def main():
    code, scenario = (sys.argv[1:] + ["promise"])[:2] if sys.argv[1:] else ("hi-IN", "promise")
    result = await asyncio.wait_for(call(code, scenario), 80)
    log = result.pop("log")
    print(json.dumps(result, ensure_ascii=False))
    for m in log:
        print("  ", f"{m['who']}: {m['text']}" if m["type"] == "text" else m)
    ok = ("FAILED" not in result and result["ledger_ok"] and result["proof_ok"] and result["private"]
          and not result["saved_too_early"] and not any(m["type"] == "error" for m in log))
    print("PASS" if ok else "FAIL")
    sys.exit(not ok)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
