# Vasooli

An AI voice agent that follows up on unpaid invoices in the buyer's own language, and records only the promises it can prove.

**AI talks, code decides, owner approves.**

Status: working demo with one fake invoice, in Hindi, Tamil and English, built for the Sarvam Year-End Hackathon.

## What it does

You play Ravi, a shop owner with an unpaid bill. The AI calls you in the browser. You can promise to pay, dispute the bill, say you already paid, ask to be called later, or talk over it. The outcome appears on the ledger page with the recording and the conversation.

## Why you can trust the ledger

Our first version let the language model run the conversation. In three test calls it read a promise back wrongly twice: ₹45,000 instead of ₹20,000, and "Friday, 4 January 2027", which is a Monday. So now:

- **Code decides.** `rules.py` works out every amount and date, and is the only way to reach the ledger. It has no AI in it.
- **Two readers must agree.** Sarvam 105B and Sarvam Prism each read the amount and day. If they differ, the AI asks again.
- **Fixed sentences.** Everything the AI says about money comes from `lines.py`, with figures filled in by code.
- **A full read-back and a clear yes.** Talking over the read-back does not count as agreeing.
- **Whole sentences only.** If the speech for a sentence does not arrive complete, it is not spoken.
- **Privacy.** The bill is not mentioned until the person confirms who they are.
- **When unsure, the owner decides.** Failed or unclear calls are marked "owner should check".

## How Sarvam is used

- `saaras:v4` (realtime) hears the buyer.
- `sarvam-prism` finds the intent and double-checks amount and day.
- `sarvam-105b` reads the amount and day, and answers simple questions. Those answers may not contain figures and are checked by Prism.
- `bulbul:v4-flash` speaks.

## Test results, 26 December 2026

- Rules: 11 of 11 tests pass.
- Typed replies: 39 in Hindi, Tamil and English. None was understood wrongly in the final run; unclear ones are asked again.
- Full voice calls: 5 of 5 pass in the final run (a promise in each language, a dispute, and talking over the read-back). Each promise recording was transcribed again and contains the right amount, year and "yes".
- Replies were heard after 1.3 to 3.3 seconds on a slow home connection.

Earlier runs failed, mostly because raw audio was too large for a slow connection. The buyer in these tests is a clear computer voice. Real voices, noise and other languages are not tested yet, and native speakers have not reviewed the sentences.

## Not built yet

- Invoice upload with Document AI and owner confirmation
- Eight more languages
- Real phone calls. Calling hours and attempt limits will be needed before that.

## Setup

Needs [uv](https://docs.astral.sh/uv/) and a [Sarvam API key](https://indus.sarvam.ai/key-management).

1. Copy `.env.example` to `.env` and add your key.
2. Run `uv run python prefetch.py` once. It saves the fixed sentences as audio, so calls start faster.
3. Run `uv run python bot.py -t webrtc`. The first start can take a few minutes.
4. Open http://localhost:7860/call and allow the microphone. Results are at http://localhost:7860/ledger.

Recordings and the ledger stay in the `data` folder on your machine.

## Tests

- `python tests/test_rules.py` checks the rules. No key needed.
- `uv run python tests/understand_check.py` checks typed replies. It uses a few Sarvam credits.
- `uv run python tests/voice_check.py hi-IN promise` phones the running bot, then checks the ledger and the recording. Other scenarios are `dispute` and `talkover`. Run one at a time, because parallel calls can overload a laptop.
- `modal run tests/page_check_modal.py` checks both pages in a real browser on Modal with a dummy key.
