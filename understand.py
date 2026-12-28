"""Turns what the buyer said into a `Heard`. Prism picks the intent; 105B only extracts amount and date."""

import asyncio
import json
import os

import aiohttp

from rules import WEEKDAYS, Heard

API = "https://api.sarvam.ai/v2"
TIMEOUT = aiohttp.ClientTimeout(total=5)

INTENTS = {
    "yes": "Agrees with or confirms what the caller just said, or says they are the person asked for",
    "no": "Says no, or says what was just read back is wrong",
    "promise": "Names an amount or a day for paying, or offers to pay, in their own words",
    "already_paid": "Says this bill has already been paid",
    "dispute": "Says the bill itself is wrong: bad or missing goods, wrong amount, never ordered",
    "discount": "Asks to reduce the bill or waive part of it",
    "refusal": "Clearly says they will not pay or cannot pay",
    "call_later": "Busy now, asks to be called at another time",
    "wrong_person": "Says this is a wrong number or they are someone else",
    "opt_out": "Asks never to be called again",
    "human": "Asks to speak to a person or the owner",
    "ask_bill": "Asks how much is due, what the bill is for, or which bill it is",
    "question": "Asks any other question, such as who is calling",
    "unclear": "Unfinished, unrelated, or impossible to understand",
}

EXTRACT = """Extract the payment amount and payment day from the buyer's message. Do not calculate anything.
amount.kind: none if no amount is said; full for the whole amount; half; number for a stated figure.
amount.value: the figure in rupees as an integer (20 hazaar = 20000, 1.5 lakh = 150000), otherwise 0.
when.kind:
- none: no day said. vague: "soon", "some time", "let me see".
- today, tomorrow, day_after_tomorrow. For a payment, a word that can mean either yesterday or tomorrow (Hindi, Punjabi and Bengali "kal") is tomorrow, and "parson" or "porshu" is day_after_tomorrow.
- in_days: "in 10 days", "after two weeks" = 14; put the days in number.
- weekday: "Friday", "this Friday", "next Friday", "coming Friday"; put it in weekday.
- weekday_of_next_week: only when they say "Friday of next week" or "next week Friday".
- day_of_month: "the 5th", "5 January"; put the day in number and month 1-12, or month 0 if not said.
- month_end: end of this month.
Use number 0, month 0 and weekday "none" when they do not apply.
Reply with one line of compact JSON only, like
{"amount":{"kind":"number","value":20000},"when":{"kind":"weekday","number":0,"month":0,"weekday":"friday"}}"""

# Prism reads the same reply on its own. Both readers must agree, or the buyer is asked again.
CHECK = {
    "amount": {
        "type": "choice",
        "instructions": "Which payment amount does the buyer state?",
        "criteria": {"none": "No amount is said", "full": "Everything, the whole bill, without naming a figure",
                     "half": "Half of it", "number": "Names a figure in rupees, such as 20,000"},
    },
    "when": {
        "type": "choice",
        "instructions": "Which payment day does the buyer state?",
        "criteria": {
            "none": "No day is said",
            "vague": "Only something vague, like soon or later",
            "today": "Today",
            "tomorrow": "Tomorrow (Hindi or Bengali kal)",
            "day_after_tomorrow": "The day after tomorrow (parson, porshu)",
            "in_days": "After a number of days or weeks",
            "weekday": "A day of the week, such as Friday, next Friday or Friday of next week",
            "day_of_month": "A calendar date, such as the 5th or 5 January",
            "month_end": "End of this month",
        },
    },
    "weekday": {
        "type": "choice",
        "instructions": "Which day of the week does the buyer name?",
        "criteria": {**{d: d.title() for d in WEEKDAYS}, "none": "No day of the week is named"},
    },
}
UNSURE = {"kind": "unsure"}
AGREES = 0.4  # how likely Prism must find 105B's reading


def agree(read: dict, check: dict) -> tuple[dict, dict]:
    """Keep only what both readers saw. `read` is 105B's, `check` is Prism's probability for each option."""
    amount, when = read.get("amount"), read.get("when")
    amount = amount if isinstance(amount, dict) else UNSURE
    when = when if isinstance(when, dict) else UNSURE
    if check["amount"].get(amount.get("kind"), 0) < AGREES:
        amount = UNSURE
    kind = str(when.get("kind")).removesuffix("_of_next_week")
    seen = check["when"]
    backed = seen.get("none", 0) + seen.get("vague", 0) if kind in ("none", "vague") else seen.get(kind, 0)
    if backed < AGREES:
        when = UNSURE
    elif kind == "weekday" and check["weekday"].get(when.get("weekday"), 0) < AGREES:
        when = UNSURE
    return amount, when


class Sarvam:
    def __init__(self, http: aiohttp.ClientSession):
        self.http = http

    async def _post(self, path: str, body: dict) -> dict:
        headers = {"api-subscription-key": os.environ["SARVAM_API_KEY"]}
        async with self.http.post(f"{API}/{path}", json=body, headers=headers, timeout=TIMEOUT) as r:
            r.raise_for_status()
            return await r.json()

    async def _intent(self, said: str, asked: str) -> tuple[str, float]:
        reply = await self._post("systemone", {
            "model": "sarvam-prism",
            "state": f"Phone call about an unpaid bill.\nCaller: {asked}\nBuyer: {said}",
            "questions": {"intent": {
                "type": "choice",
                "instructions": "What does the buyer mean, as a reply to the caller?",
                "criteria": INTENTS,
            }},
        })
        answer = reply["answers"]["intent"]
        return answer["choice"], answer["probabilities"][answer["choice"]]

    async def _chat(self, system: str, user: str, **extra) -> str:
        reply = await self._post("chat/completions", {
            "model": "sarvam-105b", "reasoning_effort": "none", "temperature": 0, "max_tokens": 200,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            **extra,
        })
        return reply["choices"][0]["message"]["content"]

    async def _read(self, said: str) -> dict:
        reply = await self._chat(EXTRACT, f"Buyer's message: {said}")
        try:
            read = json.loads(reply[reply.index("{") : reply.rindex("}") + 1])
            return read if isinstance(read, dict) else {}
        except ValueError:
            return {}  # unreadable counts as unsure

    async def _check(self, said: str) -> dict:
        body = {"model": "sarvam-prism", "state": f"Buyer: {said}", "questions": CHECK}
        return {k: v["probabilities"] for k, v in (await self._post("systemone", body))["answers"].items()}

    async def understand(self, said: str, asked: str, careful: bool = True) -> Heard:
        """`careful` always waits for both readers. Otherwise 105B is skipped when Prism sees no figure or day."""
        reading = asyncio.create_task(self._read(said))
        try:
            (intent, confidence), check = await asyncio.gather(self._intent(said, asked), self._check(said))
            if not careful and min(check["amount"].get("none", 0), check["when"].get("none", 0)) > 0.8:
                return Heard(said, intent, confidence, {"kind": "none"}, {"kind": "none"})
            return Heard(said, intent, confidence, *agree(await reading, check))
        finally:
            reading.cancel()

    async def answer(self, question: str, facts: str, language: str) -> str | None:
        """A free answer, or None unless it is short, has no figures and passes Prism's check."""
        text = (await self._chat(
            f"You are a polite AI assistant calling for a shop. Facts:\n{facts}\n"
            f"Answer the buyer in one short sentence of everyday spoken {language}, in its own script. "
            "Do not say any amount, date or number. Never offer a discount, extra time or a threat. "
            "If the facts do not answer it, say the shop owner will tell them.",
            question,
        )).strip()
        if not text or len(text) > 220 or any(c.isdigit() for c in text):
            return None
        reply = await self._post("systemone", {
            "model": "sarvam-prism",
            "state": f"Facts:\n{facts}\nBuyer asked: {question}\nReply: {text}",
            "questions": {"bad": {
                "type": "noul",
                "instructions": "Does the reply break a rule?",
                "criteria": {
                    "true": "It states an amount or date, offers a discount or extra time, threatens or "
                            "shames, or claims something the facts do not say",
                    "false": "It is polite and only uses the facts, or says the owner will tell them",
                },
            }},
        })
        return text if reply["answers"]["bad"]["noul"] < 0.3 else None
