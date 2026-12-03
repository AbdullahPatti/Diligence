import asyncio
import json
from pathlib import Path

from .models import CompanySnapshot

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