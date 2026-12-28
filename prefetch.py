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

        todo = [(c, k) for c in LINES for k in LINES[c] if k not in WITH_FIGURES]
        total = len(todo)
        for attempt in range(6):  # the speech API has a per-minute limit; saved lines are not asked again
            if attempt:
                await asyncio.sleep(30)
            results = await asyncio.gather(*(one(c, k) for c, k in todo), return_exceptions=True)
            todo = [job for job, r in zip(todo, results) if isinstance(r, BaseException)]
            failed = todo
            if not todo:
                break
    print(f"{total - len(failed)} of {total} lines ready")
    raise SystemExit(bool(failed))


if __name__ == "__main__":
    asyncio.run(main())
