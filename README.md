# Vasooli

An AI voice agent that follows up on unpaid invoices in the buyer's own language, and records only the promises it can prove.

**AI talks, code decides, owner approves.**

Status: early build for the Sarvam Year-End Hackathon. You can talk to the AI in the browser in Hindi, Tamil or English. **Promises are not checked or saved yet.**

## What works

You play Ravi, a shop owner with one fake unpaid invoice. The AI calls you.

- `saaras:v4` (realtime) listens, `sarvam-105b-conversations` replies, `bulbul:v4-flash` speaks.
- You can interrupt the AI while it is talking.

One simulated call per language on 26 December 2026, on a laptop, with a clean computer-made buyer voice:

- Hindi: replies heard after 1.7 s and 2.0 s
- Tamil: 1.9 s and 2.1 s
- English: 1.8 s and 2.3 s

Real voices and noisy lines are not tested yet.

## Why code must decide

In those three calls the language model made two mistakes when reading a promise back:

- English: it said "Friday, 4 January 2027". That day is a Monday.
- Tamil: the buyer offered ₹20,000 and it read back ₹45,000.

So the next step takes amounts and dates away from the model.

## Planned

- Classify replies with Sarvam Prism, then validate amounts and dates in plain Python.
- Save a promise only after a fixed read-back and a clear yes, with audio and transcript as proof.
- Read an invoice with Sarvam Document AI; the owner confirms every field before a call.

## Setup

Needs [uv](https://docs.astral.sh/uv/) and a [Sarvam API key](https://indus.sarvam.ai/key-management).

1. Copy `.env.example` to `.env` and add your key.
2. Run `uv run python bot.py -t webrtc`. The first start can take a few minutes.
3. Open http://localhost:7860/call and allow the microphone.

## Tests

- `uv run python tests/voice_check.py hi-IN` phones the running bot as a simulated buyer. It uses Sarvam credits. Run one language at a time, because parallel calls can overload a laptop and distort the timings.
- `modal run tests/page_check_modal.py` checks the call page in a real browser on Modal with a dummy key.
