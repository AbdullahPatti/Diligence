import uuid

import pytest

from app.store.db import get_store


def test_daily_limit_stops_at_the_limit():
    try:
        store = get_store()
    except Exception:
        pytest.skip("Postgres is not running")
    user = "test_" + uuid.uuid4().hex[:10]
    assert [store.use_question(user, 3) for _ in range(4)] == [True, True, True, False]
