"""Phones a running bot with one scenario from scripts.py and judges what reached the ledger.

Usage: python tests/scenarios_check.py 0      (set BOT_URL for the public link; uses a few Sarvam credits)

PASS: the ledger shows what was said. SAFE: it did not, but only "owner should check" was saved.
WRONG: anything else was saved. Only WRONG breaks the promise this project makes.
"""

import asyncio
import json
import sys
import time
import uuid

import aiohttp
import numpy as np
from scripts import SAY, SCENARIOS, VOICES
from voice_check import LOUD, URL, Mic, buyer_speech, connect, next_friday


class NoisyMic(Mic):
    """A shop floor: steady noise 10 dB below the voice, also while the buyer is silent."""

    def __init__(self, level: float, seed: int):
        super().__init__()
        self.level, self.random = level, np.random.default_rng(seed)

    async def recv(self):
        frame = await super().recv()
        samples = frame.to_ndarray().astype(float) + self.random.normal(0, self.level, frame.to_ndarray().shape)
        noisy = type(frame).from_ndarray(samples.clip(-32768, 32767).astype(np.int16), format="s16", layout="mono")
        noisy.sample_rate, noisy.pts, noisy.time_base = frame.sample_rate, frame.pts, frame.time_base
        return noisy


async def call(number: int) -> dict:
    name, code, turns, want, noisy = SCENARIOS[number]
    visitor, heard, log = str(uuid.uuid4()), {"last": 0.0}, []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as http:
        said = await asyncio.gather(*(buyer_speech(http, code, VOICES[code], SAY[code][t]) for t in turns))
        voice = np.sqrt(np.mean(said[0].astype(float) ** 2))
        mic = NoisyMic(voice / 10 ** 0.5, number) if noisy else Mic()
        pc, pinger = await connect(http, mic, {"language": code, "visitor": visitor}, heard, log)

    async def quiet_after_speaking(after: float, limit: float = 14):
        while heard["last"] <= after:
            if time.monotonic() - after > limit:
                raise TimeoutError("bot stayed silent")
            await asyncio.sleep(0.01)
        while time.monotonic() - heard["last"] < 1.8:
            await asyncio.sleep(0.05)

    result = {"name": name, "language": code, "noise": noisy}
    try:
        await quiet_after_speaking(time.monotonic())
        for pcm in said:
            mic.ended_at, mic.speech = None, pcm
            while mic.ended_at is None:
                await asyncio.sleep(0.01)
            await quiet_after_speaking(mic.ended_at)
    except TimeoutError as e:
        result["stopped"] = str(e)  # the ledger still decides the verdict
    finally:
        pinger.cancel()
        await pc.close()

    rows = []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as http:
        for _ in range(40):
            async with http.get(f"{URL}/api/ledger", params={"visitor": visitor}) as r:
                rows = await r.json()
            if rows and rows[0]["transcript"]:
                break
            await asyncio.sleep(0.5)
    row = rows[0] if rows else {}
    got = (row.get("kind"), row.get("amount"), row.get("due"))
    expected = (*want, next_friday() if want[0] == "promise" else None)
    result["got"], result["want"] = got, expected
    result["verdict"] = "PASS" if got == expected else "SAFE" if got[0] in (None, "review") else "WRONG"
    result["log"] = [f"{m['who']}: {m['text']}" for m in log if m["type"] == "text"]
    return result


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    assert LOUD
    outcome = asyncio.run(asyncio.wait_for(call(int(sys.argv[1])), 150))
    log = outcome.pop("log")
    print(json.dumps(outcome, ensure_ascii=False))
    if outcome["verdict"] != "PASS":
        print(*log, sep="\n  ")
    sys.exit({"PASS": 0, "SAFE": 3, "WRONG": 1}[outcome["verdict"]])
