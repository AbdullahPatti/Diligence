"""Copy PSX data into the shared database, for a deployed API that can't reach PSX itself.

Run on a computer in Pakistan (PSX blocks cloud servers abroad):

    python -m app.jobs.sync          # market list + watched + requested companies   (every 15 min)
    python -m app.jobs.sync --full   # ...plus every KSE-100 company and its prices   (once a day)

Writes to SYNC_DATABASE_URL (your Supabase string), or DATABASE_URL if that's not set.
"""

import asyncio
import logging
import sys
import time

from ..config import get_settings
from ..data.provider import LiveProvider
from ..store.db import Store

log = logging.getLogger("diligence.sync")
PRICE_DAYS = 1095  # 3 years: the longest range the site shows


async def sync(full: bool = False) -> dict:
    s = get_settings()
    store = Store(s.sync_database_url or s.database_url)
    psx = LiveProvider()
    t0 = time.time()

    market = await psx.market()
    store.put_snapshot("market", market)
    store.put_snapshot("companies", await psx.companies())

    symbols = set(store.wanted()) | set(store.watchers())
    if full:
        symbols |= {r["symbol"] for r in market if r["kse100"]}
    done, failed = [], []
    for sym in sorted(symbols):
        try:
            snap = await psx.get_company(sym)
            store.put_snapshot(f"company:{sym}", snap.model_dump(mode="json"))
            prices = await psx.get_prices(sym, PRICE_DAYS)
            store.put_snapshot(f"prices:{sym}", [p.model_dump(mode="json") for p in prices])
            store.unwant(sym)
            done.append(sym)
        except Exception as e:  # one bad page shouldn't stop the rest
            log.warning("sync: %s failed: %s", sym, e)
            failed.append(sym)
    return {"market_rows": len(market), "companies": len(done), "failed": failed, "seconds": round(time.time() - t0, 1)}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    loop = {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    print(asyncio.run(sync("--full" in sys.argv), **loop))
