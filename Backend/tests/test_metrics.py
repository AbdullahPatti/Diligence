from app.data.models import CompanySnapshot, Period, Quote
from app.tools.metrics import compare, compute_metrics, growth


def test_growth():
    assert growth(120, 100) == 20.0
    assert growth(80, 100) == -20.0
    assert growth(100, 0) is None     # no dividing by zero
    assert growth(None, 100) is None  # missing data stays missing


def test_compute_metrics():
    snap = CompanySnapshot(
        symbol="TEST",
        quote=Quote(price=100, pe_ttm=8, dividend_yield=5),
        annual=[
            Period(label="2025", sales=2000, profit_after_tax=300),
            Period(label="2024", sales=1000, profit_after_tax=200),
        ],
    )
    m = compute_metrics(snap)
    assert m["sales_growth_pct"] == 100.0   # 1000 -> 2000
    assert m["profit_growth_pct"] == 50.0   # 200 -> 300
    assert m["net_margin_pct"] == 15.0      # 300 / 2000


def test_missing_years_give_none():
    m = compute_metrics(CompanySnapshot(symbol="EMPTY"))
    assert m["sales_growth_pct"] is None
    assert m["net_margin_pct"] is None


def test_compare_picks_the_right_leader():
    metrics = {
        "A": {"pe_ttm": 8.0, "dividend_yield": 5.0},
        "B": {"pe_ttm": 6.0, "dividend_yield": 9.0},
        "C": {"pe_ttm": -3.0, "dividend_yield": None},
    }
    rows = {r["key"]: r for r in compare(metrics)}
    assert rows["pe_ttm"]["leader"] == "B"          # lowest positive P/E
    assert rows["dividend_yield"]["leader"] == "B"  # highest yield
    assert rows["price"]["leader"] is None          # price has no winner
