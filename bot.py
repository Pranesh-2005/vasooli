"""Voice call: Saaras listens, Prism and 105B understand, rules.py decides, Bulbul speaks. Run: python bot.py"""

import asyncio
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import aiohttp
from dotenv import load_dotenv
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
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

import invoice as reader
import ledger
from caller import Caller
from lines import notice, speak
from rules import Call, Invoice, may_call
from understand import Sarvam
from voice import speech

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
IST = timezone(timedelta(hours=5, minutes=30))
MAX_CALL = 240  # seconds
MAX_AT_ONCE = 4  # calls this one server handles well
PER_DAY = {"call": 150, "upload": 60, "words": 150}  # the link is public and every use costs credits
on_call: set[str] = set()

LANGUAGES = {
    "hi-IN": {"name": "Hindi", "voice": "simran_hi_recovery", "seller": "शर्मा ट्रेडर्स", "buyer": "रवि", "goods": "चालीस बोरी चावल"},
    "ta-IN": {"name": "Tamil", "voice": "nila_ta_customer", "seller": "சர்மா டிரேடர்ஸ்", "buyer": "ரவி", "goods": "நாற்பது மூட்டை அரிசி"},
    "en-IN": {"name": "Indian English", "voice": "sanchita_en_recovery", "seller": "Sharma Traders", "buyer": "Ravi", "goods": "forty bags of rice"},
    "te-IN": {"name": "Telugu", "voice": "bindu_te_customer", "seller": "శర్మ ట్రేడర్స్", "buyer": "రవి", "goods": "నలభై బస్తాల బియ్యం"},
    "kn-IN": {"name": "Kannada", "voice": "sahana_kn_customer", "seller": "ಶರ್ಮಾ ಟ್ರೇಡರ್ಸ್", "buyer": "ರವಿ", "goods": "ನಲವತ್ತು ಮೂಟೆ ಅಕ್ಕಿ"},
    "ml-IN": {"name": "Malayalam", "voice": "anagha_ml_companion", "seller": "ശർമ്മ ട്രേഡേഴ്സ്", "buyer": "രവി", "goods": "നാൽപ്പത് ചാക്ക് അരി"},
    "mr-IN": {"name": "Marathi", "voice": "ritu_mr_insurance", "seller": "शर्मा ट्रेडर्स", "buyer": "रवी", "goods": "चाळीस पोती तांदूळ"},
    "gu-IN": {"name": "Gujarati", "voice": "pooja_gu_customer", "seller": "શર્મા ટ્રેડર્સ", "buyer": "રવિ", "goods": "ચાળીસ ગૂણી ચોખા"},
    "bn-IN": {"name": "Bengali", "voice": "roopa_bn_conversational", "seller": "শর্মা ট্রেডার্স", "buyer": "রবি", "goods": "চল্লিশ বস্তা চাল"},
    "pa-IN": {"name": "Punjabi", "voice": "anand_pa_customer", "seller": "ਸ਼ਰਮਾ ਟ੍ਰੇਡਰਜ਼", "buyer": "ਰਵੀ", "goods": "ਚਾਲੀ ਬੋਰੀਆਂ ਚੌਲ"},
    "od-IN": {"name": "Odia", "voice": "subhashree_or_customer", "seller": "ଶର୍ମା ଟ୍ରେଡର୍ସ", "buyer": "ରବି", "goods": "ଚାଳିଶ ବସ୍ତା ଚାଉଳ", "stt": "or-IN"},
}


def demo_invoice(lang: dict) -> Invoice:
    """The fake bill for a quick try without uploading anything."""
    return Invoice("ST-104", lang["seller"], lang["buyer"], lang["goods"], 45000, date(2026, 11, 30))


def visitor_id(value) -> str | None:
    """The browser's own random id. It is what keeps one visitor's calls away from another's."""
    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        return None


def today() -> date:
    return datetime.now(IST).date()


async def spend(kind: str):
    if not await asyncio.to_thread(ledger.use, kind, PER_DAY[kind]):
        raise HTTPException(429, "The demo has reached today's limit. Please try again tomorrow.")


async def sent(request: Request, most: int) -> bytes:
    """The request body, refused as soon as it is too big."""
    data = b""
    async for part in request.stream():
        data += part
        if len(data) > most:
            raise HTTPException(413, "This file is too big. The limit is 5 MB.")
    return data


@app.get("/")
async def owner_page():
    return FileResponse(ROOT / "static" / "owner.html")


@app.post("/api/invoice")
async def read_invoice(request: Request):
    """Read an uploaded invoice. The file is passed on to Sarvam and not kept here."""
    data = await sent(request, reader.MAX_BYTES)
    if not reader.file_kind(data):
        raise HTTPException(415, "Please upload a PDF, JPG or PNG file.")
    await spend("upload")
    try:
        async with aiohttp.ClientSession() as http:
            return await reader.extract(http, data)
    except Exception as e:
        logger.error(f"invoice reading failed: {type(e).__name__}: {e}")
        raise HTTPException(502, "Could not read this invoice. You can type the details below.") from None


async def owner_form(request: Request) -> tuple[dict, str, Invoice]:
    try:
        form = await request.json()
        if form["language"] not in LANGUAGES:
            raise ValueError("Please choose a language.")
        return form, form["language"], reader.confirmed(form, today())
    except ValueError as e:  # bad JSON is a ValueError too
        raise HTTPException(422, str(e)) from None
    except (KeyError, TypeError):
        raise HTTPException(422, "Something is missing. Please refresh the page.") from None


def said_names(form: dict, inv: Invoice) -> Invoice:
    """The invoice with names as the owner wants them spoken, held to the same checks."""
    say = form.get("say") if isinstance(form.get("say"), dict) else {}
    try:
        return reader.confirmed({"number": inv.number, "amount": inv.amount, "due": inv.due.isoformat(),
                                 **{k: say.get(k) for k in ("seller", "buyer", "goods")}}, today())
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@app.post("/api/preview")
async def preview(request: Request):
    """The exact sentences the AI will say, so the owner approves the call and not only the form."""
    form, code, inv = await owner_form(request)
    sure = True  # the owner's own words need no check
    if not form.get("say"):
        await spend("words")
        try:
            async with aiohttp.ClientSession() as http:
                form["say"], sure = await reader.spoken(Sarvam(http), inv, LANGUAGES[code]["name"])
        except Exception as e:
            logger.error(f"wording failed: {type(e).__name__}: {e}")
            sure = False
            form["say"] = {"seller": inv.seller, "buyer": inv.buyer, "goods": inv.goods}
    spoken = said_names(form, inv)
    return {"say": form["say"], "sure": sure, "lines": [speak(code, k, spoken) for k in ("greeting", "due")]}


@app.post("/api/confirm")
async def confirm(request: Request):
    """The only way an invoice can be called about."""
    form, code, inv = await owner_form(request)
    owner = visitor_id(form.get("visitor"))
    if not owner:
        raise HTTPException(422, "Something is missing. Please refresh the page.")
    spoken = said_names(form, inv)
    if form.get("lines") != [speak(code, k, spoken) for k in ("greeting", "due")]:
        raise HTTPException(409, "The details changed after the preview. Please check it again.")
    await spend("words")
    invoice_id = str(uuid.uuid4())
    await asyncio.to_thread(ledger.add_invoice, invoice_id, owner, code, inv,
                            {"seller": spoken.seller, "buyer": spoken.buyer, "goods": spoken.goods})
    try:  # the first two lines are ready before the buyer opens the link
        async with aiohttp.ClientSession() as http:
            await asyncio.gather(*(speech(http, code, LANGUAGES[code]["voice"], t, fixed=True) for t in form["lines"]))
    except Exception as e:
        logger.warning(f"first lines not ready: {type(e).__name__}")
    return {"id": invoice_id}


@app.get("/api/invite/{invoice_id}")
def invite(invoice_id: str):
    """What the buyer's page may know before they say who they are: nothing about the bill."""
    inv = ledger.invoice(invoice_id)
    if not inv:
        raise HTTPException(404)
    return {"language": inv["language"], "open": may_call(inv["last"], inv["promised"], today())}


@app.get("/call")
async def call_page():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/ledger")
async def ledger_page():
    return FileResponse(ROOT / "static" / "ledger.html")


@app.get("/api/ledger")
def ledger_rows(visitor: str):
    rows = ledger.calls(visitor_id(visitor) or "")
    for r in rows:
        inv = ledger.invoice(r["invoice_id"]) if r["invoice_id"] else None
        spoken = inv["spoken"] if inv else demo_invoice(LANGUAGES[r["language"]])
        r["buyer"] = spoken.buyer
        if r["kind"] == "promise":
            called = datetime.fromisoformat(r["started"]).replace(tzinfo=timezone.utc).astimezone(IST).date()
            due = date.fromisoformat(r["due"])
            r["overdue"] = due < today()
            r["notice"] = notice(r["language"], spoken, r["amount"], due, called)
    return rows


@app.get("/api/audio/{call_id}")
def ledger_audio(call_id: str, visitor: str):
    owned = {c["id"] for c in ledger.calls(visitor_id(visitor) or "") if c["has_audio"]}
    if call_id not in owned:
        raise HTTPException(404)
    return FileResponse(ledger.audio_path(call_id), media_type="audio/mpeg")


async def bot(runner_args: SmallWebRTCRunnerArguments):
    body = runner_args.body if isinstance(runner_args.body, dict) else {}
    invoice_id = body.get("invoice")
    asked = await asyncio.to_thread(ledger.invoice, str(invoice_id)) if invoice_id else None
    busy = len(on_call) >= MAX_AT_ONCE
    closed = invoice_id and (invoice_id in on_call or not asked or not may_call(asked["last"], asked["promised"], today()))
    call_id = str(uuid.uuid4())
    key = invoice_id or call_id
    if not busy and not closed:
        on_call.add(key)  # before any waiting, so one link can never start two calls
        try:
            if await asyncio.to_thread(ledger.use, "call", PER_DAY["call"]):
                await run_call(runner_args, body, call_id, invoice_id, asked)
                return
        finally:
            on_call.discard(key)
    logger.info(f"call refused: {'busy' if busy else 'closed' if closed else 'daily limit'}")
    await runner_args.webrtc_connection.disconnect()


async def run_call(runner_args: SmallWebRTCRunnerArguments, body: dict, call_id: str, invoice_id: str | None,
                   asked: dict | None):
    code = asked["language"] if asked else body.get("language")
    if code not in LANGUAGES:
        code = "hi-IN"
    lang = LANGUAGES[code]
    invoice = asked["spoken"] if asked else demo_invoice(lang)
    owner = asked["visitor"] if asked else visitor_id(body.get("visitor")) or str(uuid.uuid4())
    await asyncio.to_thread(ledger.start, call_id, owner, invoice.number, code, invoice_id)
    transcript: list[dict] = []

    transport = SmallWebRTCTransport(
        webrtc_connection=runner_args.webrtc_connection,
        params=TransportParams(audio_in_enabled=True, audio_out_enabled=True),
    )
    stt = SarvamRealtimeSTTService(
        api_key=os.environ["SARVAM_API_KEY"],
        settings=SarvamRealtimeSTTService.Settings(
            model="saaras:v4",
            language=lang.get("stt", code),  # Odia has a different code for live listening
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

    caller = Caller(call_id, code, lang["name"], lang["voice"], Call(invoice, today()), Sarvam(http),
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
        await asyncio.to_thread(ledger.save_audio, call_id, audio, rate, channels)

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
        if frame.processor is transport.output():  # they can no longer hear us, so nothing can be agreed
            await worker.cancel()

    runner = WorkerRunner(handle_sigint=False)
    try:
        await runner.add_workers(worker)
        async with asyncio.timeout(MAX_CALL):
            await runner.run()
    except TimeoutError:
        logger.warning("call reached the time limit")
        await worker.cancel()
    finally:
        await asyncio.to_thread(ledger.finish, call_id, transcript)
        await http.close()


app.mount("/static", StaticFiles(directory=ROOT / "static"))

if __name__ == "__main__":
    if os.environ.get("KEEP_DAYS"):
        ledger.forget(int(os.environ["KEEP_DAYS"]))
    main()
