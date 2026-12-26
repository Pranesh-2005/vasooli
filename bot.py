"""Voice call: Saaras listens, Sarvam 105B talks, Bulbul speaks. Run: python bot.py"""

import os
from datetime import date
from pathlib import Path

import openai.resources.chat.completions  # noqa: F401  (lazy import would delay the first caller)
from dotenv import load_dotenv
from fastapi.responses import FileResponse
from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import OutputTransportMessageUrgentFrame, TTSSpeakFrame
from pipecat.observers.user_bot_latency_observer import UserBotLatencyObserver
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.runner.run import app, main
from pipecat.runner.types import SmallWebRTCRunnerArguments
from pipecat.services.sarvam.llm import SarvamLLMService
from pipecat.services.sarvam.stt import SarvamRealtimeSTTService
from pipecat.services.sarvam.tts import SarvamTTSService
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
from pipecat.workers.runner import WorkerRunner

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

LANGUAGES = {
    "hi-IN": {
        "name": "Hindi",
        "voice": "simran_hi_recovery",
        "greeting": "नमस्ते, मैं शर्मा ट्रेडर्स की तरफ़ से एक AI असिस्टेंट बोल रही हूँ। क्या मेरी बात रवि जी से हो रही है?",
    },
    "ta-IN": {
        "name": "Tamil",
        "voice": "nila_ta_customer",
        "greeting": "வணக்கம், நான் சர்மா டிரேடர்ஸ் சார்பாக பேசும் AI அசிஸ்டென்ட். நான் ரவி அவர்களிடம் பேசுகிறேனா?",
    },
    "en-IN": {
        "name": "Indian English",
        "voice": "sanchita_en_recovery",
        "greeting": "Hello, I am an AI assistant calling on behalf of Sharma Traders. Am I speaking with Ravi?",
    },
}

# ponytail: one fake invoice; comes from the owner-confirmed database on Dec 26-27.
PROMPT = """You are a polite AI assistant on a phone call for Sharma Traders, a wholesale shop.
You are calling Ravi, who runs Ravi Stores, about one unpaid invoice.

Facts (never change them or add to them):
- Invoice number: ST-104. Goods: 40 bags of rice.
- Amount due: ₹45,000. Due date: 30 November 2026.
- Today is {today}.

Rules:
- Speak only {language}, the everyday spoken kind, in its own script. Common English words are fine.
- One or two short sentences each time, at most one question. No lists, symbols or emojis.
- Until the person confirms they are Ravi, do not mention any payment or invoice.
- After that, say what is due and ask when it can be paid.
- If they promise a payment, repeat the exact amount and date and ask if that is correct.
- If they dispute the bill, stop asking for money, note the reason and say the owner will call.
- Never offer a discount, never threaten, never shame. If you do not know something, say the owner will call back.
- If they want to stop, say a short goodbye."""


@app.get("/call")
async def call_page():
    return FileResponse(ROOT / "static" / "index.html")


async def bot(runner_args: SmallWebRTCRunnerArguments):
    body = runner_args.body if isinstance(runner_args.body, dict) else {}
    code = body.get("language")
    if code not in LANGUAGES:
        code = "hi-IN"
    lang = LANGUAGES[code]
    key = os.environ["SARVAM_API_KEY"]

    transport = SmallWebRTCTransport(
        webrtc_connection=runner_args.webrtc_connection,
        params=TransportParams(audio_in_enabled=True, audio_out_enabled=True),
    )
    stt = SarvamRealtimeSTTService(
        api_key=key,
        settings=SarvamRealtimeSTTService.Settings(
            model="saaras:v4",
            language=code,
            stream_type="fast",
            silence_duration_ms=500,  # default 1000 feels slow; too low cuts people off mid-thought
        ),
    )
    llm = SarvamLLMService(
        api_key=key,
        settings=SarvamLLMService.Settings(
            model="sarvam-105b-conversations",
            system_instruction=PROMPT.format(
                language=lang["name"], today=date.today().strftime("%A, %d %B %Y")
            ),
            temperature=0.3,
            max_tokens=200,
        ),
    )
    tts = SarvamTTSService(
        api_key=key,
        settings=SarvamTTSService.Settings(
            model="bulbul:v4-flash", voice=lang["voice"], language=code, min_buffer_size=30
        ),
    )
    turns = LLMContextAggregatorPair(
        LLMContext(), user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer())
    )
    latency = UserBotLatencyObserver()
    worker = PipelineWorker(
        Pipeline(
            [transport.input(), stt, turns.user(), llm, tts, transport.output(), turns.assistant()]
        ),
        observers=[latency],
        enable_rtvi=False,
        idle_timeout_secs=60,
    )

    async def warm_up():
        """Open the LLM connection during the greeting, so the first reply does not wait for it."""
        try:
            await llm.run_inference(LLMContext([{"role": "user", "content": "hi"}]), max_tokens=1)
        except Exception as e:
            logger.warning(f"LLM warm-up failed: {type(e).__name__}")

    async def tell_page(**message):
        await worker.queue_frame(OutputTransportMessageUrgentFrame(message=message))

    @transport.event_handler("on_client_connected")
    async def on_connected(_transport, _client):
        await worker.queue_frame(TTSSpeakFrame(lang["greeting"]))
        await warm_up()

    @transport.event_handler("on_client_disconnected")
    async def on_disconnected(_transport, _client):
        await worker.cancel()

    @turns.user().event_handler("on_user_turn_stopped")
    async def on_user_turn(_aggregator, _strategy, message):
        await tell_page(type="text", who="buyer", text=message.content)

    @turns.assistant().event_handler("on_assistant_turn_stopped")
    async def on_bot_turn(_aggregator, message):
        await tell_page(type="text", who="ai", text=message.content)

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
    await runner.add_workers(worker)
    await runner.run()


if __name__ == "__main__":
    main()
