"""Calls and what was agreed in them, with transcript and recording as proof. SQLite only."""

import json
import sqlite3
import wave
from pathlib import Path

DATA = Path(__file__).parent / "data"


def _db() -> sqlite3.Connection:
    DATA.mkdir(exist_ok=True)
    db = sqlite3.connect(DATA / "ledger.db")
    db.row_factory = sqlite3.Row
    db.execute("""create table if not exists calls (
        id text primary key, visitor text not null, invoice text not null, language text not null,
        kind text, amount integer, due text, proof_from real, proof_to real,
        transcript text not null default '[]', started text not null default current_timestamp)""")
    return db


def start(call_id: str, visitor: str, invoice: str, language: str):
    with _db() as db:
        db.execute("insert into calls (id, visitor, invoice, language) values (?,?,?,?)",
                   (call_id, visitor, invoice, language))
    db.close()


def record(call_id: str, kind: str, amount: int | None, due: str | None, proof: tuple[float, float]):
    """Write the outcome once. A later write for the same call is refused."""
    with _db() as db:
        done = db.execute(
            "update calls set kind=?, amount=?, due=?, proof_from=?, proof_to=? where id=? and kind is null",
            (kind, amount, due, *proof, call_id),
        ).rowcount
    db.close()
    if done != 1:
        raise RuntimeError("outcome not saved")


def finish(call_id: str, transcript: list[dict]):
    """Keep the transcript. A call that ended without an outcome goes to the owner."""
    with _db() as db:
        db.execute("update calls set transcript=?, kind=coalesce(kind, 'review') where id=?",
                   (json.dumps(transcript, ensure_ascii=False), call_id))
    db.close()


def audio_path(call_id: str) -> Path:
    return DATA / f"{call_id}.wav"


def save_audio(call_id: str, pcm: bytes, rate: int, channels: int):
    with wave.open(str(audio_path(call_id)), "wb") as f:
        f.setnchannels(channels)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(pcm)


def calls(visitor: str) -> list[dict]:
    db = _db()
    rows = [dict(r) for r in db.execute(
        "select * from calls where visitor=? and kind is not null order by started desc limit 50", (visitor,))]
    db.close()
    for r in rows:
        del r["visitor"]
        r["transcript"] = json.loads(r["transcript"])
        r["has_audio"] = audio_path(r["id"]).exists()
    return rows
