"""Sits where a chat model normally would: hears a turn, lets the rules decide, speaks a fixed line."""

import asyncio
import time
from collections.abc import Awaitable, Callable

from loguru import logger
from pipecat.frames.frames import (
    BotStoppedSpeakingFrame,
    Frame,
    InterruptionFrame,
    LLMContextFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

import ledger
from lines import LINES, speak
from rules import Call, Step
from understand import Sarvam
from voice import RATE, speech

WITH_FIGURES = ("confirm", "saved")  # every other line is the same in each call for this invoice


class Caller(FrameProcessor):
    def __init__(self, call_id: str, code: str, language: str, voice: str, call: Call, sarvam: Sarvam,
                 on_line: Callable[[str], Awaitable[None]], hang_up: Callable[[], Awaitable[None]]):
        super().__init__()
        self.call_id, self.code, self.language, self.voice = call_id, code, language, voice
        self.call, self.sarvam, self.on_line, self.hang_up = call, sarvam, on_line, hang_up
        self.asked = ""
        self.playing = "done"  # our last line: playing, cut (buyer talked over it) or done
        self.ends_at = 0.0  # when that line can have finished playing at the earliest
        self.used = 0  # buyer messages already answered
        self.ending = False
        self.started = time.monotonic()
        self.proof_from = 0.0

    def clock(self) -> float:
        return round(time.monotonic() - self.started, 1)

    async def greet(self):
        self.started = time.monotonic()
        await self._say(speak(self.code, "greeting", self.call.invoice), fixed=True)

    async def warm_up(self):
        """While the greeting plays, open connections and fetch any fixed line not on disk yet."""
        inv = self.call.invoice
        try:
            await self.sarvam.understand("hello", "hello")
        except Exception as e:
            logger.warning(f"warm-up: {type(e).__name__}")
        for key in LINES[self.code]:  # one at a time, so it never competes with the call itself
            if key not in WITH_FIGURES and not self.sarvam.http.closed:
                await self._fetch(speak(self.code, key, inv), fixed=True)

    async def on_silence(self):
        if self.call.state == "done":
            await self.hang_up()
        else:
            await self._act(self.call.silence())

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if self.playing == "playing":
            if isinstance(frame, InterruptionFrame):
                self.playing = "cut"
            elif isinstance(frame, BotStoppedSpeakingFrame):
                # a broken connection reports "stopped" at once, and then nobody heard the line
                self.playing = "done" if time.monotonic() >= self.ends_at else "cut"
                if self.ending:
                    await self.hang_up()
        if not isinstance(frame, LLMContextFrame):
            await self.push_frame(frame, direction)
            return
        turns = [m["content"] for m in frame.context.get_messages()
                 if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str)]
        said = " ".join(turns[self.used :]).strip()  # includes a turn we were cut off from answering
        if not said or self.call.state == "done":
            return
        try:
            t = time.monotonic()
            heard = await self.sarvam.understand(said, self.asked, careful=self.call.state == "confirm")
            step = self.call.step(heard, self.playing == "done")
            self.used = len(turns)
            logger.info(f"{self.code} heard {heard.intent} {heard.confidence:.2f} {heard.amount} {heard.when} "
                        f"(line {self.playing}) -> {step.line} in {time.monotonic() - t:.2f}s")
            answer = None
            if step.line == "answer":
                inv = self.call.invoice
                facts = (f"Shop: {inv.seller}. Buyer: {inv.buyer}. The bill is for {inv.goods}. "
                         "The caller is an AI assistant working for the shop.")
                answer = await self.sarvam.answer(said, facts, self.language)
        except Exception as e:  # never guess: end politely and leave it to the owner
            logger.error(f"understanding failed: {type(e).__name__}: {e}")
            step, answer = self.call.failure(), None
        await self._act(step, answer)

    async def _act(self, step: Step, answer: str | None = None):
        if step.event:
            try:
                await asyncio.to_thread(ledger.record, self.call_id, step.event, step.amount,
                                        step.due.isoformat() if step.due else None, (self.proof_from, self.clock()))
            except Exception as e:
                logger.error(f"ledger write failed: {type(e).__name__}: {e}")
                step = self.call.failure()  # never tell the buyer it was saved when it was not
        if step.line == "answer":
            lines = LINES[self.code]
            text = f"{answer or lines['owner_will_tell']} {lines['back_to_due']}"
        else:
            text = speak(self.code, step.line, self.call.invoice, step.amount, step.due)
        if step.line == "dispute_ask":
            self.proof_from = max(0.0, self.clock() - 8)  # keep the complaint itself in the clip
        self.ending = step.end
        await self._say(text, fixed=step.line not in (*WITH_FIGURES, "answer"))

    async def _fetch(self, text: str, fixed: bool = False):
        try:
            await speech(self.sarvam.http, self.code, self.voice, text, fixed)
        except Exception as e:
            logger.warning(f"prefetch: {type(e).__name__}")

    async def _say(self, text: str, fixed: bool = False):
        self.asked, self.playing = text, "cut"  # not heard until it has played to the end
        try:
            pcm = await speech(self.sarvam.http, self.code, self.voice, text, fixed)
        except Exception as e:
            logger.error(f"speech failed: {type(e).__name__}: {e}")
            await self.hang_up()  # nothing was said, so nothing can be agreed
            return
        if text == speak(self.code, "confirm", self.call.invoice, self.call.amount, self.call.due):
            self.proof_from = self.clock()
            saved = speak(self.code, "saved", self.call.invoice, self.call.amount, self.call.due)
            self.create_task(self._fetch(saved))  # ready by the time they say yes
        await self.on_line(text)
        self.playing = "playing"
        self.ends_at = time.monotonic() + 0.9 * len(pcm) / (2 * RATE)
        await self.push_frame(TTSStartedFrame())
        await self.push_frame(TTSAudioRawFrame(audio=pcm, sample_rate=RATE, num_channels=1))
        await self.push_frame(TTSStoppedFrame())
