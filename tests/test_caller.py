"""A read-back counts as heard only if it had time to play. Run: uv run python tests/test_caller.py"""

import asyncio
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from loguru import logger

logger.remove()
import caller as module
from pipecat.frames.frames import BotStoppedSpeakingFrame, InterruptionFrame
from pipecat.processors.frame_processor import FrameDirection
from rules import Call, Invoice


async def main():
    inv = Invoice("ST-104", "Sharma Traders", "Ravi", "rice", 45000, date(2026, 11, 30))

    async def nothing(*_):
        pass

    async def half_second(*_, **__):
        return bytes(module.RATE)

    module.speech = half_second
    c = module.Caller("id", "en-IN", "English", "v", Call(inv, date(2026, 12, 26)), type("S", (), {"http": None})(),
                      nothing, nothing)
    c.push_frame = nothing

    async def after(wait, frame):
        await c._say("Is that correct?")
        time.sleep(wait)
        await c.process_frame(frame, FrameDirection.UPSTREAM)
        return c.playing

    assert await after(0, BotStoppedSpeakingFrame()) == "cut"  # dead connection: "stopped" straight away
    assert await after(0.5, BotStoppedSpeakingFrame()) == "done"
    assert await after(0.3, InterruptionFrame()) == "cut"
    print("ok")


asyncio.run(main())
