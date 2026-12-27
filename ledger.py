"""Confirmed invoices, calls and what was agreed in them, with transcript and recording as proof. SQLite only."""

import json
import sqlite3
from datetime import date
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from rules import Invoice

DATA = Path(__file__).parent / "data"


def _db() -> sqlite3.Connection:
    DATA.mkdir(exist_ok=True)
    db = sqlite3.connect(DATA / "ledger.db")
    db.row_factory = sqlite3.Row
    db.execute("""create table if not exists calls (
        id text primary key, visitor text not null, invoice text not null, language text not null,
        kind text, amount integer, due text, proof_from real, proof_to real,
        transcript text not null default '[]', started text not null default current_timestamp)""")
    if "invoice_id" not in {r["name"] for r in db.execute("pragma table_info(calls)")}:
        db.execute("alter table calls add column invoice_id text")  # ledgers made before uploads existed
    db.execute("""create table if not exists invoices (
        id text primary key, visitor text not null, language text not null, number text not null,
        seller text not null, buyer text not null, goods text not null, amount integer not null, due text not null,
        say text not null, created text not null default current_timestamp)""")
    db.execute("create table if not exists uses (kind text not null, at text not null default current_timestamp)")
    return db


def use(kind: str, per_day: int) -> bool:
    """Count one use of something that costs credits. False once today's limit is reached."""
    with _db() as db:
        db.execute("begin immediate")
        used = db.execute("select count(*) from uses where kind=? and at > datetime('now', '-1 day')", (kind,))
        ok = used.fetchone()[0] < per_day
        if ok:
            db.execute("insert into uses (kind) values (?)", (kind,))
    db.close()
    return ok


def forget(days: int):
    """Delete calls, recordings and invoices older than this. The public demo should not keep people's voices."""
    old = f"-{int(days)} days"
    with _db() as db:
        for r in db.execute("select id from calls where started < datetime('now', ?)", (old,)).fetchall():
            audio_path(r["id"]).unlink(missing_ok=True)
        db.execute("delete from calls where started < datetime('now', ?)", (old,))
        db.execute("delete from invoices where created < datetime('now', ?)", (old,))
    db.close()


def add_invoice(invoice_id: str, visitor: str, language: str, inv: Invoice, say: dict):
    with _db() as db:
        db.execute("insert into invoices (id, visitor, language, number, seller, buyer, goods, amount, due, say) "
                   "values (?,?,?,?,?,?,?,?,?,?)",
                   (invoice_id, visitor, language, inv.number, inv.seller, inv.buyer, inv.goods, inv.amount,
                    inv.due.isoformat(), json.dumps(say, ensure_ascii=False)))
    db.close()


def invoice(invoice_id: str) -> dict | None:
    """The confirmed invoice, `spoken` as the AI says it, and how the last call about it ended."""
    db = _db()
    row = db.execute("select * from invoices where id=?", (invoice_id,)).fetchone()
    last = db.execute("select kind, due from calls where invoice_id=? and kind is not null "
                      "order by started desc, rowid desc limit 1", (invoice_id,)).fetchone()
    db.close()
    if not row:
        return None
    say = json.loads(row["say"])
    return {
        "visitor": row["visitor"], "language": row["language"],
        "spoken": Invoice(row["number"], say["seller"], say["buyer"], say["goods"], row["amount"],
                          date.fromisoformat(row["due"])),
        "last": last["kind"] if last else None,
        "promised": date.fromisoformat(last["due"]) if last and last["due"] else None,
    }


def start(call_id: str, visitor: str, invoice: str, language: str, invoice_id: str | None = None):
    with _db() as db:
        db.execute("insert into calls (id, visitor, invoice, language, invoice_id) values (?,?,?,?,?)",
                   (call_id, visitor, invoice, language, invoice_id))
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
    return DATA / f"{call_id}.mp3"


def save_audio(call_id: str, pcm: bytes, rate: int, channels: int):
    """MP3, because raw audio is ten times bigger and owners listen on slow connections."""
    samples = np.frombuffer(pcm, np.int16).reshape(1, -1)
    step = 1152 * channels
    with av.open(str(audio_path(call_id)), "w", format="mp3") as f:
        out = f.add_stream("libmp3lame", rate=rate, layout="stereo" if channels == 2 else "mono", bit_rate=64000)
        to_mp3 = av.AudioResampler("s16p", out.layout, rate, frame_size=1152)
        for i in range(0, samples.shape[1], step):
            frame = av.AudioFrame.from_ndarray(samples[:, i : i + step], "s16", out.layout.name)
            frame.sample_rate, frame.pts, frame.time_base = rate, i // channels, Fraction(1, rate)
            for part in to_mp3.resample(frame):
                f.mux(out.encode(part))
        for part in to_mp3.resample(None):
            f.mux(out.encode(part))
        f.mux(out.encode(None))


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
