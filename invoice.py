"""Reads an uploaded invoice with Sarvam Document AI. It only suggests: the owner confirms every field."""

import asyncio
import json
import os
import re
import time
from datetime import date

import aiohttp

from rules import Invoice

API = "https://api.sarvam.ai/doc-ai/v1/job"
MAX_BYTES = 5_000_000
KINDS = {b"%PDF": ("invoice.pdf", "application/pdf"), b"\x89PNG": ("invoice.png", "image/png"),
         b"\xff\xd8\xff": ("invoice.jpg", "image/jpeg")}
SCHEMA = {
    "type": "object",
    "properties": {
        "number": {"type": "string", "description": "Invoice or bill number, exactly as printed"},
        "seller": {"type": "string", "description": "Name of the business that issued the invoice"},
        "buyer": {"type": "string", "description": "Name of the customer the invoice is billed to"},
        "quantity": {"type": "string", "description": "How many packs of the main item, with the pack name but not its "
                                                      "size. For 30 of 'Wheat, 50 kg bag', write: 30 bags"},
        "item": {"type": "string", "description": "Name of the main item only, without quantity or pack size. "
                                                  "For 'Wheat, 50 kg bag', write: Wheat"},
        "amount": {"type": "number", "description": "Balance still to be paid, in INR. If no balance is printed, the "
                                                    "grand total including GST. Never a subtotal or a tax amount"},
        "due": {"type": "string", "description": "Payment due date as YYYY-MM-DD. Null if no due date is printed. "
                                                 "Never the invoice date"},
    },
}


def file_kind(data: bytes) -> tuple[str, str] | None:
    """Name and type from the file's own first bytes, not from what the browser claims."""
    return next((v for k, v in KINDS.items() if data.startswith(k)), None)


async def extract(http: aiohttp.ClientSession, data: bytes) -> dict:
    """{"number": {"value": ..., "confidence": 0-1}, ...} for every field of the owner's form."""
    headers = {"api-subscription-key": os.environ["SARVAM_API_KEY"]}
    name, kind = file_kind(data)
    form = aiohttp.FormData({"schema": json.dumps(SCHEMA), "output_format": "json"})
    form.add_field("file", data, filename=name, content_type=kind)

    async def get(path: str) -> dict:
        async with http.get(f"{API}/{path}", headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as r:
            r.raise_for_status()
            return await r.json()

    async with http.post(f"{API}/extract", data=form, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as r:
        r.raise_for_status()
        job = (await r.json())["job_id"]
    give_up = time.monotonic() + 90
    while (status := (await get(f"{job}/status"))["status"]) not in ("completed", "partially_completed"):
        if status in ("failed", "rejected") or time.monotonic() > give_up:
            raise RuntimeError(f"extract {status}")
        await asyncio.sleep(1.5)
    reply = await get(f"{job}/results")
    found, notes = reply.get("result") or {}, reply.get("annotations") or {}
    out = {k: {"value": found.get(k), "confidence": (notes.get(k) or {}).get("confidence") or 0}
           for k in SCHEMA["properties"]}
    parts = [out.pop("quantity"), out.pop("item")]
    out["goods"] = {"value": " ".join(str(p["value"]) for p in parts if p["value"]) or None,
                    "confidence": min(p["confidence"] for p in parts)}
    return out


def confirmed(form: dict, today: date) -> Invoice:
    """What the owner typed or accepted, checked. Raises ValueError with a message for the owner."""
    text = {}
    for key, label, most in (("number", "invoice number", 30), ("seller", "your shop name", 60),
                             ("buyer", "buyer's name", 60), ("goods", "what was sold", 80)):
        text[key] = " ".join(str(form.get(key) or "").split())
        if not text[key] or len(text[key]) > most or re.search(r"[<>{}\[\]]|https?:|www\.", text[key]):
            raise ValueError(f"Please check {label}. It needs 1 to {most} characters and no links.")
    raw = str(form.get("amount") or "").replace(",", "").replace("₹", "").strip()
    if not re.fullmatch(r"[0-9]{1,8}", raw) or not 1 <= int(raw) <= 10_000_000:
        raise ValueError("Please enter the amount in whole rupees, up to ₹1,00,00,000.")
    try:
        due = date.fromisoformat(str(form.get("due") or ""))
    except ValueError:
        raise ValueError("Please enter the due date.") from None
    if due >= today:
        raise ValueError("This bill is not overdue yet, so there is nothing to call about.")
    if (today - due).days > 3 * 365:
        raise ValueError("This bill is more than three years old. Please check the due date.")
    return Invoice(text["number"], text["seller"], text["buyer"], text["goods"], int(raw), due)


async def spoken(sarvam, inv: Invoice, language: str) -> tuple[dict, bool]:
    """How the names and goods sound in the call language, and whether Prism agrees they mean the same.

    Only a suggestion: the owner sees the full sentence and can change it.
    """
    names = {"seller": inv.seller, "buyer": inv.buyer, "goods": inv.goods}
    reply = await sarvam._chat(
        f"Prepare words for a phone call in everyday spoken {language}. Return the same JSON keys. "
        f"seller and buyer: write the name in the script of {language}, do not translate it, and leave out titles, "
        f"M/s and Pvt Ltd. goods: the given goods as a short natural phrase in {language}. Write numbers "
        "as words and keep each unit as it is. Leave out the pack size. Add nothing: if no quantity is given, say only "
        "the item. Reply with one line of JSON only.",
        json.dumps(names, ensure_ascii=False),
    )
    try:
        out = json.loads(reply[reply.index("{") : reply.rindex("}") + 1])
    except ValueError:
        out = {}
    say = {k: v.strip() if isinstance(v := out.get(k), str) and 0 < len(v.strip()) <= 60 else names[k] for k in names}
    check = await sarvam._post("systemone", {
        "model": "sarvam-prism",
        "state": f"On the bill: {inv.goods}\nSpoken in {language}: {say['goods']}",
        "questions": {"same": {
            "type": "noul",
            "instructions": "Does the spoken phrase match the goods on the bill?",
            "criteria": {
                "true": "The same item and quantity, and any unit is the same. Leaving out a brand or pack size is fine",
                "false": "A different item, quantity or unit, such as kilos instead of bags, or a quantity or "
                         "duration that is not on the bill",
            },
        }},
    })
    return say, check["answers"]["same"]["noul"] > 0.7
