"""DATA_MODE=synced: read PSX data from snapshots in Postgres instead of calling PSX.

Why: PSX refuses connections from cloud servers abroad (Render), but works from Pakistan.
So a computer in Pakistan runs `python -m app.jobs.sync`, which writes snapshots to the shared
database, and the deployed API reads them here. A company nobody has synced yet is queued,
and the next sync fetches it.
"""

import asyncio
from datetime import date, timedelta

from .models import CompanySnapshot, PricePoint


class NotSyncedYet(Exception):
    pass


class SyncedProvider:
    def _store(self):
        from ..store.db import get_store
        return get_store()

    async def _get(self, key: str):
        return await asyncio.to_thread(self._store().get_snapshot, key)

    async def market(self) -> list[dict]:
        return await self._get("market") or []

    async def companies(self) -> dict[str, str]:
        return await self._get("companies") or {}

    async def known_symbols(self) -> set[str]:
        return {r["symbol"] for r in await self.market()}

    async def get_company(self, symbol: str) -> CompanySnapshot:
        symbol = symbol.upper()
        data = await self._get(f"company:{symbol}")
        if data is None:
            if symbol in await self.companies():
                await asyncio.to_thread(self._store().want, symbol)
            raise NotSyncedYet(f"{symbol} hasn't been fetched from PSX yet. It's queued; try again in about 15 minutes.")
        return CompanySnapshot.model_validate(data)

    async def get_prices(self, symbol: str, days: int = 365) -> list[PricePoint]:
        data = await self._get(f"prices:{symbol.upper()}") or []
        since = (date.today() - timedelta(days=days)).isoformat()
        return [PricePoint.model_validate(p) for p in data if p["date"] >= since]

    async def sector_members(self, sector: str, limit: int) -> list[str]:
        return []
