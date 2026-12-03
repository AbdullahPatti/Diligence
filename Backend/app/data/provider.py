import asyncio
import json
import time
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from .company_page import BASE_URL, parse_company_page
from .models import CompanySnapshot, PricePoint, Quote
from .parsing import parse_number

FIXTURE_DIR = Path(__file__).parent / "fixtures"


class DataError(Exception):
    """Raised when a company cannot be loaded."""


class FixtureProvider:
    """Loads fake company data from JSON files."""

    def __init__(self, directory: Path = FIXTURE_DIR, delay: float = 0.0, fail_first: set[str] | None = None):
        self.directory = directory
        self.delay = delay
        self.fail_first = fail_first or set()
        self._already_failed: set[str] = set()

    async def get_company(self, symbol: str) -> CompanySnapshot:
        if self.delay:
            await asyncio.sleep(self.delay)
        symbol = symbol.upper()
        if symbol in self.fail_first and symbol not in self._already_failed:
            self._already_failed.add(symbol)
            raise DataError(f"{symbol}: timeout (simulated)")
        path = self.directory / f"{symbol}.json"
        if not path.exists():
            raise DataError(f"No data for {symbol}")
        raw = json.loads(path.read_text())
        return CompanySnapshot.model_validate(raw)
    
    async def known_symbols(self) -> set[str]:
        """All tickers we have data for: FFC.json -> FFC"""
        return {p.stem for p in self.directory.glob("*.json")}

    async def companies(self) -> dict[str, str]:
        """ticker -> company name"""
        out = {}
        for p in self.directory.glob("*.json"):
            out[p.stem] = json.loads(p.read_text()).get("name") or p.stem
        return out


def missing_fields(snap: CompanySnapshot) -> list[str]:
    """Which important pieces we could not get, so the report can say so."""
    missing = []
    if snap.quote.price is None:
        missing.append("price")
    if snap.quote.pe_ttm is None:
        missing.append("pe_ratio")
    if not snap.annual:
        missing.append("yearly_results")
    if not snap.quarterly:
        missing.append("quarterly_results")
    return missing


def _code(x) -> str:
    """Sector codes come as 809.0 or '0809'. Make both '809'."""
    try:
        return str(int(float(x)))
    except (TypeError, ValueError):
        return str(x).strip()


class LiveProvider:
    """Real PSX data: psxdata for the screener and prices, our parser for company pages."""

    def __init__(self, cache_minutes: int = 15):
        import psxdata  # imported here, so fixture mode never needs it
        from psxdata.scrapers.base import BaseScraper

        self._psx = psxdata
        self._scraper = BaseScraper()  # handles the token PSX requires
        self._ttl = cache_minutes * 60
        self._cache: dict[str, tuple[float, CompanySnapshot]] = {}
        self._sectors: dict[str, str] | None = None
        self._companies: dict[str, str] | None = None
        self._companies_at = 0.0

    # ----- small blocking helpers (run in a thread) -----

    def _fetch_page(self, symbol: str) -> str:
        return self._scraper._request("GET", f"{BASE_URL}/company/{symbol}").text

    def _screener_row(self, symbol: str) -> dict:
        df = self._psx.screener()  # psxdata caches this for 15 minutes
        rows = df[df["symbol"] == symbol]
        return {} if rows.empty else rows.iloc[0].to_dict()

    def _sector_name(self, code) -> str | None:
        if code is None:
            return None
        if self._sectors is None:
            df = self._psx.sectors()
            self._sectors = {_code(r["sector_code"]): r["sector_name"] for _, r in df.iterrows()}
        return self._sectors.get(_code(code), _code(code))

    def _load_companies(self) -> dict[str, str]:
        listed = set(self._psx.screener()["symbol"].str.upper())  # only symbols that trade
        df = self._psx.symbols()
        df = df[~df["is_debt"] & ~df["is_etf"]]                    # no bonds, no ETFs
        return {s.upper(): n for s, n in zip(df["symbol"], df["name"]) if s.upper() in listed}

    async def companies(self) -> dict[str, str]:
        if self._companies is None or time.time() - self._companies_at > 24 * 3600:
            self._companies = await asyncio.to_thread(self._load_companies)
            self._companies_at = time.time()  # the list changes rarely: reload once a day
        return self._companies

    # ----- the provider methods -----

    async def get_company(self, symbol: str) -> CompanySnapshot:
        symbol = symbol.upper()
        hit = self._cache.get(symbol)
        if hit and time.time() - hit[0] < self._ttl:
            return hit[1].model_copy(deep=True)  # don't hit PSX again for 15 minutes

        # page and screener at the same time
        page, row = await asyncio.gather(
            asyncio.to_thread(self._fetch_page, symbol),
            asyncio.to_thread(self._screener_row, symbol),
            return_exceptions=True,
        )
        if isinstance(row, Exception):
            row = {}
        if not row and isinstance(page, Exception):
            raise DataError(f"PSX did not answer for {symbol}")
        if not row:
            raise DataError(f"{symbol} is not listed on PSX")

        parsed = parse_company_page(page) if isinstance(page, str) else {}
        sector = await asyncio.to_thread(self._sector_name, row.get("sector"))

        snap = CompanySnapshot(
            symbol=symbol,
            name=parsed.get("name") or symbol,
            sector=sector,
            quote=Quote(
                price=parse_number(row.get("price")),
                change_pct=parse_number(row.get("change_pct")),
                pe_ttm=parse_number(row.get("pe_ratio")) or None,  # the screener shows 0 when there is no P/E
                dividend_yield=parse_number(row.get("dividend_yield")),
                change_1y_pct=parse_number(row.get("change_1y_pct")),
                market_cap=parsed.get("market_cap"),
            ),
            annual=parsed.get("annual", []),
            quarterly=parsed.get("quarterly", []),
            ratios=parsed.get("ratios", []),
            announcements=parsed.get("announcements", [])[:10],
            sources=[f"{BASE_URL}/company/{symbol}", f"{BASE_URL}/screener"],
        )
        snap.missing = missing_fields(snap)
        if isinstance(page, Exception):
            snap.missing.append("company_page")
        self._cache[symbol] = (time.time(), snap)
        return snap

    async def get_prices(self, symbol: str, days: int = 365) -> list[PricePoint]:
        import pandas as pd

        start = (date.today() - timedelta(days=days)).isoformat()
        df = await asyncio.to_thread(self._psx.stocks, symbol.upper(), start)
        if df is None or df.empty:
            return []
        if "is_anomaly" in df.columns:
            df = df[~df["is_anomaly"]]  # drop the rows psxdata flagged
        df = df.assign(date=pd.to_datetime(df["date"]).dt.date).sort_values("date")  # oldest first
        return [PricePoint(date=d, close=float(c)) for d, c in zip(df["date"], df["close"])]

    async def known_symbols(self) -> set[str]:
        df = await asyncio.to_thread(self._psx.screener)
        return set(df["symbol"].str.upper())

    async def sector_members(self, sector: str, limit: int) -> list[str]:
        return []  # Step 12b


@lru_cache
def get_provider():
    """Fixture or live data, depending on DATA_MODE in .env."""
    from ..config import get_settings

    return LiveProvider() if get_settings().data_mode == "live" else FixtureProvider()
