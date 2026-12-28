"""Run: python tests/test_rules.py"""

import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from lines import LINES, rupees, speak
from understand import agree
from invoice import confirmed, file_kind
from rules import Call, Heard, Invoice, may_call, numbers_in, resolve_amount, resolve_date

SAT = date(2026, 12, 26)
INV = Invoice("ST-104", "Sharma Traders", "Ravi", "rice", 45000, date(2026, 11, 30))
FRI = {"kind": "weekday", "weekday": "friday"}


def num(v):
    return {"kind": "number", "value": v}


def say(call, intent, text="", conf=0.95, amount=None, when=None, heard_all=True):
    return call.step(Heard(text, intent, conf, amount or {}, when or {}), heard_all)


def asked():
    c = Call(INV, SAT)
    assert say(c, "yes").line == "due"
    return c


def confirming():
    c = asked()
    s = say(c, "promise", "20,000 Friday", amount=num(20000), when=FRI)
    assert (s.line, s.amount, s.due, s.event) == ("confirm", 20000, date(2027, 1, 1), None)
    return c


FORM = {"number": "ST-104", "seller": "Sharma Traders", "buyer": "Ravi  Stores", "goods": "rice", "amount": "45,000",
        "due": "2026-11-30"}


def test_owner_form():
    inv = confirmed(FORM, SAT)
    assert (inv.buyer, inv.amount, inv.due) == ("Ravi Stores", 45000, date(2026, 11, 30))
    for bad in ({"amount": "0"}, {"amount": "-5"}, {"amount": "45000.50"}, {"amount": "99999999"}, {"amount": "४५"},
                {"due": ""}, {"due": "2026-12-26"}, {"due": "2020-01-01"}, {"due": "30/11/2026"}, {"buyer": " "},
                {"seller": "x" * 61}, {"goods": "see https://a.b"}, {"seller": "{balance}"}):
        try:
            confirmed({**FORM, **bad}, SAT)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")
    assert file_kind(b"%PDF-1.7")[1] == "application/pdf" and file_kind(b"<html>") is None


def test_calling_again():
    assert may_call(None, None, SAT) and may_call("review", None, SAT) and may_call("call_later", None, SAT)
    for stop in ("dispute", "opt_out", "claims_paid", "wrong_person", "handoff", "refusal"):
        assert not may_call(stop, None, SAT)
    assert not may_call("promise", SAT, SAT)  # they still have today
    assert may_call("promise", date(2026, 12, 25), SAT)


def test_next_week_needs_the_word():
    when = {"kind": "weekday_of_next_week", "weekday": "friday"}

    def due(text):
        c = Call(INV, date(2026, 12, 28))  # a Monday
        say(c, "yes")
        return say(c, "promise", text, amount=num(20000), when=when).due

    for text in ("next Friday 20,000", "ஓகே, நெக்ஸ்ட் ஃப்ரைடே ₹20,000", "వచ్చే శుక్రవారం 20,000",
                 "ಮುಂದಿನ ಶುಕ್ರವಾರ 20,000", "അടുത്ത വെള്ളിയാഴ്ച 20,000", "अगले शुक्रवार को 20,000"):
        assert due(text) == date(2027, 1, 1), text
    for text in ("Friday of next week, 20,000", "अगले हफ्ते शुक्रवार 20,000", "వచ్చే వారం శుక్రవారం 20,000",
                 "அடுத்த வாரம் வெள்ளிக்கிழமை 20,000", "അടുത്ത ആഴ്ച വെള്ളിയാഴ്ച 20,000"):
        assert due(text) == date(2027, 1, 8), text


def test_dates():
    def d(kind, **k):
        return resolve_date({"kind": kind, **k}, SAT)

    assert d("weekday", weekday="friday") == date(2027, 1, 1)  # the model said 4 January
    assert d("weekday", weekday="saturday") == date(2027, 1, 2)
    assert d("weekday_of_next_week", weekday="monday") == date(2026, 12, 28)
    assert d("tomorrow") == date(2026, 12, 27) and d("in_days", number=10) == date(2027, 1, 5)
    assert d("month_end") == date(2026, 12, 31)
    assert d("day_of_month", number=5) == date(2027, 1, 5)
    assert d("day_of_month", number=30) == date(2026, 12, 30)
    assert d("day_of_month", number=31, month=2) is None
    assert d("day_of_month", number=0) is None and d("vague") is None and resolve_date({}, SAT) is None


def test_amounts():
    assert resolve_amount(num(20000), "₹20,000 தரேன்", 45000) == 20000
    assert resolve_amount(num(20000), "20 हज़ार", 45000) == 20000
    assert resolve_amount(num(20000), "२०,००० रुपये", 45000) == 20000
    assert resolve_amount(num(45000), "20,000 next Friday", 45000) is None  # invented figure
    assert resolve_amount({"kind": "half"}, "half", 45000) == 22500
    assert resolve_amount(num(-5), "", 45000) is None
    assert 150000 in numbers_in("1.5 lakh")


def test_promise_needs_clear_yes():
    s = say(confirming(), "yes")
    assert (s.event, s.amount, s.due, s.end) == ("promise", 20000, date(2027, 1, 1), True)
    assert say(confirming(), "yes", conf=0.75).event is None
    assert say(confirming(), "yes", heard_all=False).line == "confirm"  # talked over the read-back
    assert say(confirming(), "unclear", conf=0.4).line == "confirm"
    c = confirming()
    c.silence()  # "can you hear me?"
    assert say(c, "yes").line == "confirm" and say(c, "yes").event == "promise"
    c = confirming()
    assert say(c, "question").line == "answer" and say(c, "yes").event is None
    s = say(confirming(), "no", "15,000", conf=0.46, amount=num(15000))
    assert (s.line, s.amount, s.event) == ("confirm", 15000, None)
    c = confirming()
    assert say(c, "no").line == "ask_again" and say(c, "yes").event is None


def test_disagreeing_readers_never_save():
    assert say(confirming(), "yes", when={"kind": "unsure"}).line == "repeat"
    assert say(confirming(), "yes", amount={"kind": "unsure"}).event is None
    check = {"amount": {"none": 0.9}, "when": {"weekday": 0.9}, "weekday": {"saturday": 0.9}}
    amount, when = agree({"amount": num(45000), "when": {**FRI, "weekday": "saturday"}}, check)
    assert amount["kind"] == "unsure" and when["weekday"] == "saturday"
    assert agree({"when": FRI}, check)[1]["kind"] == "unsure" and agree({}, check)[0]["kind"] == "unsure"


def test_correction_is_read_back_again():
    c = confirming()
    s = say(c, "yes", "yes but 15,000", amount=num(15000))
    assert (s.line, s.amount, s.event) == ("confirm", 15000, None)
    assert say(c, "yes").amount == 15000


def test_missing_parts():
    c = asked()
    assert say(c, "promise", when=FRI).line == "ask_full"
    assert say(c, "yes").amount == 45000
    c = asked()
    assert say(c, "promise", "10,000", amount=num(10000)).line == "ask_date"
    assert say(c, "promise", when={"kind": "vague"}).line == "ask_date"
    assert say(c, "promise", when={"kind": "tomorrow"}).amount == 10000


def test_limits():
    assert say(asked(), "promise", "90,000", amount=num(90000), when=FRI).line == "too_much"
    s = say(asked(), "promise", when={"kind": "in_days", "number": 200}, amount={"kind": "full"})
    assert (s.line, s.event) == ("too_late", "review")


def test_debt_is_private_until_identity():
    for intent in ("question", "promise", "human", "dispute", "discount", "already_paid", "refusal"):
        assert say(Call(INV, SAT), intent).line == "identity_again", intent
    assert say(Call(INV, SAT), "no").event == "wrong_person"


def test_endings():
    for intent, event in {"already_paid": "claims_paid", "refusal": "refusal", "opt_out": "opt_out",
                          "call_later": "call_later", "human": "handoff"}.items():
        s = say(confirming(), intent)
        assert (s.event, s.end) == (event, True)
    c = confirming()
    assert say(c, "dispute").line == "dispute_ask" and say(c, "yes").event == "dispute"
    assert say(asked(), "discount").event is None


def test_gives_up_politely():
    c = asked()
    assert [say(c, "yes", conf=0.2).line for _ in range(3)] == ["repeat", "repeat", "handoff"]
    c = confirming()
    assert [say(c, "yes", conf=0.2).line for _ in range(3)] == ["confirm", "confirm", "handoff"]
    c = Call(INV, SAT)
    assert [say(c, "question").line for _ in range(3)][-1] == "goodbye"
    c = asked()
    assert not c.silence().end and c.silence().event == "review"
    assert say(c, "yes").event is None  # nothing is saved after the call is over


def test_every_line_is_translated():
    steps = set(re.findall(r'Step\(\s*"(\w+)"', (ROOT / "rules.py").read_text("utf-8")))
    steps |= {"greeting", "handoff", "goodbye", "paid_noted", "refusal", "call_later"}
    for code, lines in LINES.items():
        assert steps - {"answer"} <= set(lines), (code, steps - set(lines))
        for key in lines:
            text = speak(code, key, INV, 20000, date(2027, 1, 1))
            assert "{" not in text, (code, key)
        assert "20,000" in speak(code, "confirm", INV, 20000, date(2027, 1, 1))
        for private in ("greeting", "identity_again", "wrong_person", "opt_out", "goodbye", "trouble"):
            assert not re.search(r"\d", lines[private]) and "{amount" not in lines[private]
    assert rupees(150000) == "₹1,50,000" and rupees(12345678) == "₹1,23,45,678" and rupees(500) == "₹500"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
