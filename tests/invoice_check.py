"""Uploads the sample bill to a running bot, confirms it as the owner would, then phones the buyer's link.

Usage: python tests/invoice_check.py hi-IN     (set BOT_URL to test the public link; uses a few Sarvam credits)
"""

import asyncio
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import aiohttp

ROOT = Path(__file__).parent.parent
URL = os.environ.get("BOT_URL", "http://localhost:7860")
WANT = {"number": "ST-104", "seller": "Sharma Traders", "buyer": "Ravi Stores", "amount": 45000, "due": "2026-11-30"}


async def main():
    code, visitor = (sys.argv[1:] or ["hi-IN"])[0], str(uuid.uuid4())
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=100)) as http:
        t = time.monotonic()
        async with http.post(f"{URL}/api/invoice", data=(ROOT / "static" / "sample-bill.png").read_bytes()) as r:
            found = await r.json()
            assert r.status == 200, found
        print(f"read in {time.monotonic() - t:.1f}s", found)
        got = {k: found[k]["value"] for k in WANT}
        assert got == WANT, got
        async with http.post(f"{URL}/api/invoice", data=b"<html>not a bill") as r:
            assert r.status == 415
        form = {k: v["value"] for k, v in found.items()} | {"language": code, "visitor": visitor}
        async with http.post(f"{URL}/api/preview", json=form) as r:
            seen = await r.json()
            assert r.status == 200, seen
        print(*seen["lines"], sep="\n")
        assert "₹45,000" in seen["lines"][1]
        async with http.post(f"{URL}/api/confirm", json={**form, **seen, "amount": 54000}) as r:
            assert r.status == 409, "an amount the owner did not see was accepted"
        async with http.post(f"{URL}/api/confirm", json={**form, **seen}) as r:
            invoice = (await r.json())["id"]
        async with http.get(f"{URL}/api/invite/{invoice}") as r:
            assert await r.json() == {"language": code, "open": True}
        env = {**os.environ, "INVOICE": invoice, "VISITOR": visitor}
        failed = (await asyncio.to_thread(
            subprocess.run, [sys.executable, str(ROOT / "tests" / "voice_check.py"), code, "promise"], env=env)).returncode
        async with http.get(f"{URL}/api/invite/{invoice}") as r:
            closed = not (await r.json())["open"]
        print("link closes after a promise:", closed)
    print("ALL PASS" if closed and not failed else "FAIL")
    sys.exit(bool(failed or not closed))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
