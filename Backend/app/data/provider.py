import asyncio
import json
from pathlib import Path

from .models import CompanySnapshot

FIXTURE_DIR = Path(__file__).parent / "fixtures"


class DataError(Exception):
    """Raised when a company cannot be loaded."""


class FixtureProvider:
    """Loads fake company data from JSON files."""

    def __init__(self, directory: Path = FIXTURE_DIR, delay: float = 0.0):
        self.directory = directory
        self.delay = delay  # pretend network time, in seconds

    async def get_company(self, symbol: str) -> CompanySnapshot:
        if self.delay:
            await asyncio.sleep(self.delay)  # waits without blocking other tasks
        path = self.directory / f"{symbol.upper()}.json"
        if not path.exists():
            raise DataError(f"No data for {symbol}")
        raw = json.loads(path.read_text())
        return CompanySnapshot.model_validate(raw)