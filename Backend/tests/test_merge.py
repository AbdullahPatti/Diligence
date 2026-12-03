from app.agent.graph import merge_dicts


def test_merge_dicts():
    assert merge_dicts({"A": 1}, {"B": 2}) == {"A": 1, "B": 2}          # keeps old
    assert merge_dicts({"A": 1, "B": 2}, {"A": None}) == {"B": 2}       # None deletes
    assert merge_dicts({"A": 1}, {"__reset__": True}) == {}             # reset forgets old
    assert merge_dicts({"A": 1}, {"__reset__": True, "C": 3}) == {"C": 3}
