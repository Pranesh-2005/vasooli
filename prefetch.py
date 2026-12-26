"""Saves every fixed line to disk, so calls do not depend on the network for them. Run once: python prefetch.py"""

import asyncio

import aiohttp

from bot import LANGUAGES, demo_invoice
from caller import WITH_FIGURES
from lines import LINES, speak
from voice import speech


async def main():
    limit = asyncio.Semaphore(3)
    async with aiohttp.ClientSession() as http:

        async def one(code, key):
            async with limit:
                lang = LANGUAGES[code]
                await speech(http, code, lang["voice"], speak(code, key, demo_invoice(lang)), fixed=True)

        jobs = [one(c, k) for c in LINES for k in LINES[c] if k not in WITH_FIGURES]
        failed = [r for r in await asyncio.gather(*jobs, return_exceptions=True) if r]
    print(f"{len(jobs) - len(failed)} of {len(jobs)} lines ready")
    raise SystemExit(bool(failed))


if __name__ == "__main__":
    asyncio.run(main())
