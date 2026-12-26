"""Voice call: Saaras listens, Prism and 105B understand, rules.py decides, Bulbul speaks. Run: python bot.py"""

import os
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import aiohttp
from dotenv import load_dotenv
from fastapi import HTTPException
from fastapi.responses import FileResponse
from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import EndFrame, OutputTransportMessageUrgentFrame
from pipecat.observers.user_bot_latency_observer import UserBotLatencyObserver
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.audio.audio_buffer_processor import AudioBufferProcessor
from pipecat.runner.run import app, main
from pipecat.runner.types import SmallWebRTCRunnerArguments
from pipecat.services.sarvam.stt import SarvamRealtimeSTTService
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
from pipecat.workers.runner import WorkerRunner

import ledger
from caller import Caller
from rules import Call, Invoice
from understand import Sarvam

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
IST = timezone(timedelta(hours=5, minutes=30))

LANGUAGES = {
    "hi-IN": {"name": "Hindi", "voice": "simran_hi_recovery", "seller": "शर्मा ट्रेडर्स", "buyer": "रवि", "goods": "चालीस बोरी चावल"},
    "ta-IN": {"name": "Tamil", "voice": "nila_ta_customer", "seller": "சர்மா டிரேடர்ஸ்", "buyer": "ரவி", "goods": "நாற்பது மூட்டை அரிசி"},
    "en-IN": {"name": "Indian English", "voice": "sanchita_en_recovery", "seller": "Sharma Traders", "buyer": "Ravi", "goods": "forty bags of rice"},
}


def demo_invoice(lang: dict) -> Invoice:
    # ponytail: one fake invoice; owner-confirmed uploads replace it on Dec 27.
    return Invoice("ST-104", lang["seller"], lang["buyer"], lang["goods"], 45000, date(2026, 11, 30))


def visitor_id(value) -> str | None:
    """The browser's own random id. It is what keeps one visitor's calls away from another's."""
    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        return None


@app.get("/call")
async def call_page():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/ledger")
async def ledger_page():
    return FileResponse(ROOT / "static" / "ledger.html")


@app.get("/api/ledger")
def ledger_rows(visitor: str):
    return ledger.calls(visitor_id(visitor) or "")


@app.get("/api/audio/{call_id}")
def ledger_audio(call_id: str, visitor: str):
    owned = {c["id"] for c in ledger.calls(visitor_id(visitor) or "") if c["has_audio"]}
    if call_id not in owned:
        raise HTTPException(404)
    return FileResponse(ledger.audio_path(call_id), media_type="audio/wav")


async def bot(runner_args: SmallWebRTCRunnerArguments):
    body = runner_args.body if isinstance(runner_args.body, dict) else {}
    code = body.get("language")
    if code not in LANGUAGES:
        code = "hi-IN"
    lang = LANGUAGES[code]
    call_id = str(uuid.uuid4())
    invoice = demo_invoice(lang)
    ledger.start(call_id, visitor_id(body.get("visitor")) or str(uuid.uuid4()), invoice.number, code)
    transcript: list[dict] = []

    transport = SmallWebRTCTransport(
        webrtc_connection=runner_args.webrtc_connection,
        params=TransportParams(audio_in_enabled=True, audio_out_enabled=True),
    )
    stt = SarvamRealtimeSTTService(
        api_key=os.environ["SARVAM_API_KEY"],
        settings=SarvamRealtimeSTTService.Settings(
            model="saaras:v4",
            language=code,
            stream_type="fast",
            silence_duration_ms=500,  # default 1000 feels slow; too low cuts people off mid-thought
        ),
    )
    turns = LLMContextAggregatorPair(
        LLMContext(), user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer(), user_idle_timeout=8)
    )
    latency = UserBotLatencyObserver()
    recorder = AudioBufferProcessor(num_channels=2)  # buyer on the left, AI on the right
    http = aiohttp.ClientSession()

    async def hang_up():
        await worker.queue_frame(EndFrame())  # plays out what is already queued first

    async def on_line(text: str):
        transcript.append({"t": caller.clock(), "who": "ai", "text": text})
        await tell_page(type="text", who="ai", text=text)

    caller = Caller(call_id, code, lang["name"], lang["voice"], Call(invoice, datetime.now(IST).date()), Sarvam(http),
                    on_line, hang_up)
    worker = PipelineWorker(
        Pipeline(
            [transport.input(), stt, turns.user(), caller, transport.output(), recorder, turns.assistant()]
        ),
        observers=[latency],
        enable_rtvi=False,
        idle_timeout_secs=60,
    )

    async def tell_page(**message):
        await worker.queue_frame(OutputTransportMessageUrgentFrame(message=message))

    @transport.event_handler("on_client_connected")
    async def on_connected(_transport, _client):
        await recorder.start_recording()
        await caller.greet()
        await caller.warm_up()

    @transport.event_handler("on_client_disconnected")
    async def on_disconnected(_transport, _client):
        await worker.cancel()

    @turns.user().event_handler("on_user_turn_stopped")
    async def on_user_turn(_aggregator, _strategy, message):
        transcript.append({"t": caller.clock(), "who": "buyer", "text": message.content})
        await tell_page(type="text", who="buyer", text=message.content)

    @turns.user().event_handler("on_user_turn_idle")
    async def on_user_idle(_aggregator):
        await caller.on_silence()

    @recorder.event_handler("on_audio_data")
    async def on_audio(_recorder, audio, rate, channels):
        ledger.save_audio(call_id, audio, rate, channels)

    @latency.event_handler("on_latency_measured")
    async def on_latency(_observer, seconds):
        await tell_page(type="latency", seconds=round(seconds, 2))

    @latency.event_handler("on_latency_breakdown")
    async def on_breakdown(_observer, breakdown):
        for line in breakdown.turn_contribution_lines():
            logger.info(f"latency {code} {line}")

    @worker.event_handler("on_pipeline_error")
    async def on_error(_worker, frame):
        logger.error(f"call error: {frame.error}")
        await tell_page(type="error")

    runner = WorkerRunner(handle_sigint=False)
    try:
        await runner.add_workers(worker)
        await runner.run()
    finally:
        ledger.finish(call_id, transcript)
        await http.close()


if __name__ == "__main__":
    main()
