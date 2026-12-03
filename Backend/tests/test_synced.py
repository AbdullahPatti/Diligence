import pytest

from app.data import synced
from app.data.synced import NotSyncedYet, SyncedProvider


class FakeStore:
    def __init__(self):
        self.data = {
            "market": [{"symbol": "FFC", "kse100": True}],
            "companies": {"FFC": "Fauji Fertilizer", "LUCK": "Lucky Cement"},
            "prices:FFC": [{"date": "2000-01-01", "close": 1.0}, {"date": "2999-01-01", "close": 2.0}],
        }
        self.wants = set()

    def get_snapshot(self, key):
        return self.data.get(key)

    def want(self, symbol):
        self.wants.add(symbol)


@pytest.fixture
def provider(monkeypatch):
    store = FakeStore()
    monkeypatch.setattr(SyncedProvider, "_store", lambda self: store)
    return SyncedProvider(), store


async def test_reads_market_and_filters_old_prices(provider):
    p, _ = provider
    assert await p.known_symbols() == {"FFC"}
    prices = await p.get_prices("ffc", 30)
    assert [x.close for x in prices] == [2.0]   # the year-2000 point is outside 30 days


async def test_missing_company_is_queued_for_the_next_sync(provider):
    p, store = provider
    with pytest.raises(NotSyncedYet):
        await p.get_company("LUCK")
    assert store.wants == {"LUCK"}
    with pytest.raises(NotSyncedYet):
        await p.get_company("NOTREAL")             # unknown tickers are not queued
    assert store.wants == {"LUCK"}
