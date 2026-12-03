"""Daily refresh after PSX closes: fresh data for every watched stock, and alerts for big news.

Runs inside the API server (see lifespan in app/api/main.py), or by hand:
    python -m app.jobs.refresh
"""

import asyncio
import logging
from datetime import datetime, time, timedelta, timezone

from ..data.provider import get_provider
from ..store.db import get_store

logger = logging.getLogger(__name__)

PKT = timezone(timedelta(hours=5))   # Pakistan has no daylight saving
RUN_AT = time(16, 30)                # PSX closes at 15:30; give the data an hour to settle
BIG_MOVE_PCT = 5.0


def next_run(now: datetime) -> datetime:
    """The next weekday at 16:30 Pakistan time."""
    run = now.astimezone(PKT).replace(hour=RUN_AT.hour, minute=RUN_AT.minute, second=0, microsecond=0)
    if run <= now:
        run += timedelta(days=1)
    while run.weekday() >= 5:  # Saturday, Sunday: market closed
        run += timedelta(days=1)
    return run


def alerts_for(snap, today) -> list[tuple[str, str, str | None]]:
    """(kind, message, url) for anything a watcher should hear about today."""
    out = []
    change = snap.quote.change_pct
    if change is not None and abs(change) >= BIG_MOVE_PCT:
        word = "rose" if change > 0 else "fell"
        out.append(("move", f"{snap.symbol} {word} {abs(change):.2f}% today, to {snap.quote.price}", None))
    for a in snap.announcements:
        if a.date == today and a.category in ("results", "dividend"):
            out.append((a.category, f"{snap.symbol}: {a.title}", a.url))
    return out


async def refresh_and_alert() -> int:
    """Refetch every watched symbol and store new alerts. Returns how many alerts were added."""
    store, provider = get_store(), get_provider()
    watchers = await asyncio.to_thread(store.watchers)
    if hasattr(provider, "_cache"):
        provider._cache.clear()  # force fresh data, not the 15-minute cache
    today = datetime.now(PKT).date()
    added = 0
    for symbol, users in watchers.items():
        try:
            snap = await provider.get_company(symbol)
        except Exception as e:
            logger.warning("refresh: could not fetch %s: %s", symbol, e)
            continue
        for kind, message, url in alerts_for(snap, today):
            for user_id in users:
                if await asyncio.to_thread(store.add_alert, user_id, symbol, kind, today.isoformat(), message, url):
                    added += 1
        await asyncio.sleep(1)  # be polite to PSX
    logger.info("refresh: %d symbols, %d new alerts", len(watchers), added)
    return added


async def daily_loop() -> None:
    """Sleep until 16:30 PKT on the next weekday, refresh, repeat."""
    while True:
        run = next_run(datetime.now(timezone.utc))
        await asyncio.sleep((run - datetime.now(timezone.utc)).total_seconds())
        try:
            await refresh_and_alert()
        except Exception:
            logger.exception("daily refresh failed")


if __name__ == "__main__":
    from ..config import get_settings
    get_settings()
    logging.basicConfig(level=logging.INFO)
    print("New alerts:", asyncio.run(refresh_and_alert(), loop_factory=asyncio.SelectorEventLoop))
