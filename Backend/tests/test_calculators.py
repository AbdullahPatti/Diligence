import pytest

from app.tools.calculators import dividend_income, future_value, implied_price, shares_for_amount, total_return


def test_shares_for_amount():
    assert shares_for_amount(100_000, 576.73) == {"shares": 173, "cost_pkr": 99774.29, "left_over_pkr": 225.71}


def test_dividend_income():
    r = dividend_income(100_000, 500, 10)
    assert r["shares"] == 200 and r["yearly_income_pkr"] == 10_000 and r["monthly_average_pkr"] == 833.33


def test_total_return_with_dividends_and_years():
    r = total_return(buy_price=100, current_price=121, shares=10, dividends_per_share=0, years=2)
    assert r["gain_pkr"] == 210 and r["return_pct"] == 21.0 and r["yearly_rate_pct"] == 10.0


def test_implied_price():
    assert implied_price(eps=51.69, pe=10)["implied_price_pkr"] == 516.9


def test_future_value_zero_rate_is_just_savings():
    r = future_value(1000, 0, 2, monthly_addition_pkr=100)
    assert r["final_value_pkr"] == 3400 and r["growth_pkr"] == 0 and len(r["value_by_year_pkr"]) == 2


def test_bad_input_is_refused():
    with pytest.raises(ValueError):
        shares_for_amount(-5, 100)


def test_comparison_csv():
    from app.tools.exports import comparison_csv
    out = comparison_csv([{"label": "P/E", "values": {"FFC": 10.3, "LUCK": None}, "leader": "FFC"}])
    assert out.splitlines() == ["metric,FFC,LUCK,leader", "P/E,10.3,,FFC"]
