# Vasooli

An AI voice agent that follows up on unpaid invoices in the buyer's own language, and records only the promises it can prove.

**AI talks, code decides, owner approves.**

**Try it: https://praneshmadhan646--vasooli-web.ap-south.modal.run** (the first visit can take about 15 seconds to wake up)

Status: working demo in 11 languages (Hindi, Tamil, English, Telugu, Kannada, Malayalam, Marathi, Gujarati, Bengali, Punjabi and Odia), built for the Sarvam Year-End Hackathon.

## What it does

1. **Add an unpaid bill.** Upload a PDF, JPG or PNG, or use the sample. Sarvam Document AI fills in the details and marks the ones to check.
2. **Approve the call.** You see the exact opening lines the AI will say, in the buyer's language, with the figures.
3. **Send the link.** The buyer opens it and talks to the AI in the browser. They can promise to pay, dispute the bill, say it is paid, ask for a later call or for the owner, or opt out.
4. **See the ledger.** Each outcome has the recording, the conversation and, for a promise, a draft reminder you can copy. Nothing is sent for you.

The quick test call skips the bill and uses a made-up one.

## Why you can trust the ledger

Our first version let the language model run the conversation. In three test calls it read a promise back wrongly twice: ₹45,000 instead of ₹20,000, and "Friday, 4 January 2027", which is a Monday. So now:

- **Code decides.** `rules.py` works out every amount and date, and is the only way to reach the ledger. It has no AI in it.
- **Two readers must agree.** Sarvam 105B and Sarvam Prism each read the amount and day. If they differ, the AI asks again.
- **Fixed sentences.** Everything the AI says about money comes from `lines.py` and `lines_regional.py`, with figures filled in by code.
- **"Next week" only if they said it.** "Next Friday" means the coming Friday unless the buyer also says a word for "week".
- **A full read-back and a clear yes.** Talking over the read-back does not count as agreeing.
- **Unheard means not agreed.** If the connection breaks during the read-back, a "yes" does not count.
- **Whole sentences only.** If the speech for a sentence does not arrive complete, it is not spoken.
- **Privacy.** The bill is not mentioned until the person confirms who they are.
- **No call without approval.** If any detail changes after the preview, it must be approved again.
- **The link closes itself.** After a promise, dispute, "already paid", refusal or opt-out, the AI cannot call about that bill again. It reopens only if the promised day passes.
- **When unsure, the owner decides.** Failed or unclear calls are marked "owner should check".

## How Sarvam is used

- Document AI (Extract) reads the bill, with a confidence for each field.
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

27 December 2026, on the public link:

- Full calls, made from Modal's machines: 12 of 12 pass on the final version, in two rounds on freshly started servers. Each round has three calls from uploaded bill to saved promise (Hindi, Tamil, English), two disputes, and one that talks over the read-back. Replies were heard after 1.2 to 2.3 seconds.
- Earlier the same day several calls froze. The server was reading saved speech from a slow disk on the thread that carries live audio. Disk work now runs separately. No frozen call saved a wrong promise.
- The sample bill was read correctly as an image, a PDF and a rough tilted photo. It has a total of ₹50,000 and a balance of ₹45,000, and the balance was picked each time. Only this one layout has been tested.
- Rules: 13 of 13 tests pass.

28 December 2026, all 11 languages on the public link:

- 35 scripted calls, made from Modal's machines, on the final version: all 35 ended with the right ledger entry. They cover a promise in each of the 11 languages (8 as plain calls, 3 only with noise or mixed language), noise, mixed language, disputes, wrong person, discount requests, a changed amount, an amount above the bill, a vague answer, "already paid", opt-out, refusal and "call later".
- 6 more calls (bill upload to saved promise, disputes and talking over the read-back) also pass. Replies in those were heard after 1.3 to 1.6 seconds.
- Typed replies: 87 across the 11 languages, none understood wrongly; 6 were asked again.
- Rules: 14 of 14 tests pass.
- Before the final version, one call was wrong: in Tamil mixed with English, "next Friday" was read back as the Friday of the following week. The test buyer said yes, so it was saved a week late. Code now requires the word "week" before it moves a date to the following week.
- In the first run of the day, the first 12 calls stalled and ended as "owner should check". The cause was not found. Later runs on freshly started servers did not repeat it.

What these tests do not show: the buyer is a clear computer voice, and the "noisy" calls add steady hiss, not traffic, a television or other people talking. The sentences in the eight new languages were written without a native speaker. A second model translated them back to English to check the meaning, which says nothing about how natural they sound.

## Privacy and limits of the public demo

- Please use made-up bills. The uploaded file goes to Sarvam and is not kept by this app.
- Bills, recordings and conversations older than 7 days are deleted when the server starts.
- There is no login. Your ledger belongs to your browser, so clearing browser data loses it.
- Calls end after 4 minutes. There are daily limits, because each use costs credits.
- Calls need a network that allows WebRTC. Some mobile or office networks may block it.

## Not built yet

- Real phone calls. Calling hours and attempt limits will be needed before that.

## Setup

Needs [uv](https://docs.astral.sh/uv/) and a [Sarvam API key](https://indus.sarvam.ai/key-management).

1. Copy `.env.example` to `.env` and add your key.
2. Run `uv run python prefetch.py` once. It saves the fixed sentences as audio, so calls start faster.
3. Run `uv run python bot.py -t webrtc`. The first start can take a few minutes.
4. Open http://localhost:7860 to add a bill, or http://localhost:7860/call for a quick test, and allow the microphone. Results are at http://localhost:7860/ledger.

Recordings and the ledger stay in the `data` folder on your machine.

## Tests

- `uv run python tests/test_rules.py` checks the rules. No key needed.
- `uv run python tests/test_caller.py` checks that a read-back nobody could hear does not count. No key needed.
- `uv run python tests/understand_check.py` checks typed replies. It uses a few Sarvam credits.
- `uv run python tests/voice_check.py hi-IN promise` phones the running bot, then checks the ledger and the recording. Other scenarios are `dispute` and `talkover`. Run one at a time, because parallel calls can overload a laptop.
- `uv run python tests/invoice_check.py hi-IN` uploads the sample bill, approves it and phones the link. Set `BOT_URL` to test the public link.
- `modal run tests/live_check_modal.py --url <public link>` makes six calls to the public link from Modal. Add `--scenarios` for the 35 calls in `tests/scripts.py`.
- `modal run tests/page_check_modal.py` checks all pages in a real browser on Modal with a dummy key.

## Deploy

`modal deploy deploy.py` puts it on Modal in Mumbai. After changing the fixed sentences, run `modal run deploy.py::prefetch`. It needs a Modal secret called `vasooli-sarvam` with `SARVAM_API_KEY`, and costs nothing while idle.
