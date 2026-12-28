"""Decides every step of a call. No AI and no network here: amounts, dates and what gets saved."""

import re
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

SURE = 0.7  # below this, ask again instead of guessing
SURE_YES = 0.8  # a promise is saved only above this
MAX_DAYS = 60  # later promises go to the owner

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass(frozen=True)
class Invoice:
    number: str
    seller: str
    buyer: str
    goods: str
    amount: int
    due: date


@dataclass(frozen=True)
class Heard:
    """One buyer turn, as understood by Prism (intent) and 105B (what amount and date were said)."""

    text: str
    intent: str
    confidence: float
    amount: dict = field(default_factory=dict)  # {"kind": none|full|half|number|unsure, "value": int}
    when: dict = field(default_factory=dict)  # {"kind": none|vague|today|..., see resolve_date}


@dataclass(frozen=True)
class Step:
    line: str  # which fixed line to say
    end: bool = False
    event: str | None = None  # what to write in the ledger
    amount: int | None = None
    due: date | None = None


# "week" as a word of its own. It hides inside "Friday" in Telugu, Kannada and Malayalam, hence the word start.
WEEK = re.compile(r"(?:^|\s)(?:week|वीक|हफ्त|हफ़्त|सप्ताह|आठवड|અઠવાડિ|સપ્તાહ|সপ্তাহ|হপ্তা|ਹਫ਼ਤ|ਹਫਤ|ସପ୍ତାହ|வார|வீக்|వార|వీక్|ವಾರ|ವೀಕ್|ആഴ്ച|വീക്ക്)", re.I)


def numbers_in(text: str) -> set[int]:
    """Numbers in a transcript, in any Indian script, with thousand/lakh readings of small ones."""
    found = set()
    for raw in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        value = float(raw.replace(",", "").rstrip("."))
        found |= {round(value * k) for k in (1, 1_000, 100_000)}
    return found


def resolve_amount(said: dict, text: str, balance: int) -> int | None:
    kind = said.get("kind")
    if kind == "full":
        return balance
    if kind == "half":
        return balance // 2
    value = said.get("value")
    if kind != "number" or not isinstance(value, int) or value <= 0:
        return None
    heard = numbers_in(text)
    return value if not heard or value in heard else None  # the model must not invent a figure


def resolve_date(said: dict, today: date) -> date | None:
    kind, n = said.get("kind"), said.get("number") or 0
    if kind in ("today", "tomorrow", "day_after_tomorrow"):
        return today + timedelta(["today", "tomorrow", "day_after_tomorrow"].index(kind))
    if kind == "in_days" and 0 < n <= 365:
        return today + timedelta(n)
    if kind in ("weekday", "weekday_of_next_week") and said.get("weekday") in WEEKDAYS:
        target = WEEKDAYS.index(said["weekday"])
        if kind == "weekday_of_next_week":
            return today + timedelta(7 - today.weekday() + target)
        return today + timedelta((target - today.weekday() - 1) % 7 + 1)
    if kind == "month_end":
        return (today.replace(day=1) + timedelta(32)).replace(day=1) - timedelta(1)
    if kind == "day_of_month":
        month = said.get("month") or 0
        for ahead in range(13):
            y, m = divmod(today.year * 12 + today.month - 1 + ahead, 12)
            if month and m + 1 != month:
                continue
            try:
                day = date(y, m + 1, n)
            except ValueError:
                continue
            if day >= today:
                return day
    return None


def may_call(last: str | None, promised: date | None, today: date) -> bool:
    """Whether the AI may ring about a bill again, given how the last call ended. Otherwise it is the owner's turn."""
    if last == "promise":
        return promised is not None and promised < today
    return last in (None, "review", "call_later")


class Call:
    """The conversation as a state machine. `step` is the only way anything reaches the ledger."""

    def __init__(self, invoice: Invoice, today: date):
        self.invoice, self.today = invoice, today
        self.state = "identity"  # identity, ask, confirm, dispute, done
        self.amount: int | None = None
        self.due: date | None = None
        self.last_line = "greeting"
        self.misses = 0

    def step(self, heard: Heard, heard_all: bool = True) -> Step:
        """`heard_all` is False when the buyer talked over our last line."""
        s = self._decide(heard, heard_all)
        missed = heard.confidence < SURE or s.line in ("repeat", "identity_again")
        self.misses = self.misses + 1 if missed else 0
        if self.misses > 2:
            s = Step("handoff" if self.state != "identity" else "goodbye", True, "review")
        return self._did(s)

    def silence(self) -> Step:
        if self.last_line == "still_there":
            return self._did(Step("goodbye", True, "review"))
        return self._did(Step("still_there"))

    def failure(self) -> Step:
        return self._did(Step("trouble", True, "review"))

    def _did(self, s: Step) -> Step:
        self.last_line = s.line
        if s.end:
            self.state = "done"
        return s

    def _decide(self, h: Heard, heard_all: bool) -> Step:
        if self.state == "done":
            return Step("goodbye", True)
        if self.state == "dispute":  # whatever they say now is the reason
            return Step("dispute_saved", True, "dispute")
        if h.confidence < SURE:
            if self.state == "identity":
                return Step("identity_again")
            if h.intent in ("no", "promise") and h.amount.get("kind") == "number":
                return self._promise(replace(h, intent="promise"), heard_all)  # is read back anyway
            return self._read_back() if self.state == "confirm" else Step("repeat")
        if h.intent == "opt_out":
            return Step("opt_out", True, "opt_out")
        if h.intent == "wrong_person":
            return Step("wrong_person", True, "wrong_person")
        if self.state == "identity":
            return self._identity(h)

        ends = {
            "already_paid": "claims_paid",
            "call_later": "call_later",
            "refusal": "refusal",
            "human": "handoff",
        }
        if h.intent in ends:
            line = {"already_paid": "paid_noted", "human": "handoff"}.get(h.intent, h.intent)
            return Step(line, True, ends[h.intent])
        if h.intent == "dispute":
            self.state, self.amount, self.due = "dispute", None, None
            return Step("dispute_ask")
        if h.intent == "discount":
            return Step("no_discount")
        if h.intent == "ask_bill":
            return Step("due")
        if h.intent == "question":
            return Step("answer")
        return self._promise(h, heard_all)

    def _identity(self, h: Heard) -> Step:
        if h.intent == "yes":
            self.state = "ask"
            return Step("due")
        if h.intent == "no":
            return Step("wrong_person", True, "wrong_person")
        if h.intent == "call_later":
            return Step("call_later", True, "call_later")
        return Step("identity_again")  # never mention the debt before this is settled

    def _promise(self, h: Heard, heard_all: bool) -> Step:
        amount = resolve_amount(h.amount, h.text, self.invoice.amount)
        when = h.when
        if when.get("kind") == "weekday_of_next_week" and not WEEK.search(h.text):
            when = {**when, "kind": "weekday"}  # "next Friday" is the coming one unless they say "week"
        due = resolve_date(when, self.today)
        if "unsure" in (h.amount.get("kind"), h.when.get("kind")):
            return Step("repeat")  # the two readers disagreed
        if h.amount.get("kind") == "number" and amount is None:
            return Step("repeat")
        changed = (amount and amount != self.amount) or (due and due != self.due)

        if self.state == "confirm" and not changed:
            if h.intent == "yes":
                heard_it = heard_all and self.last_line == "confirm"
                if h.confidence < SURE_YES or not heard_it:
                    return self._read_back()
                return Step("saved", True, "promise", self.amount, self.due)
            if h.intent == "no":
                self.state, self.amount, self.due = "ask", None, None
                return Step("ask_again")
            return self._read_back()
        if h.intent == "no" and not changed:
            return Step("ask_again")
        if h.intent == "yes" and self.last_line == "ask_full":
            amount = amount or self.invoice.amount
        elif h.intent not in ("promise", "yes") and not changed:
            return Step("repeat")

        self.state = "ask"
        if amount and amount > self.invoice.amount:
            return Step("too_much")
        self.amount, self.due = amount or self.amount, due or self.due
        if self.due and (self.due - self.today).days > MAX_DAYS:
            return Step("too_late", True, "review", self.amount, self.due)
        if not self.due:
            return Step("ask_date")
        if not self.amount:
            return Step("ask_full")
        return self._read_back()

    def _read_back(self) -> Step:
        self.state = "confirm"
        return Step("confirm", amount=self.amount, due=self.due)
