"""Investor calculators. Plain Python, so the numbers are exact and testable.

One copy, used three ways: the /api/calc routes, the agent's tool calls, and the MCP server.
They explain arithmetic; none of them says whether to buy or sell.
"""

import math


def _r(x: float, d: int = 2) -> float:
    return round(x, d)


def shares_for_amount(amount_pkr: float, price: float) -> dict:
    """How many whole shares an amount buys, and what is left over."""
    if amount_pkr <= 0 or price <= 0:
        raise ValueError("amount and price must be positive")
    shares = math.floor(amount_pkr / price)
    cost = shares * price
    return {"shares": shares, "cost_pkr": _r(cost), "left_over_pkr": _r(amount_pkr - cost)}


def dividend_income(amount_pkr: float, price: float, dividend_yield_pct: float) -> dict:
    """Yearly cash dividends from investing an amount, if the current yield stays the same."""
    if dividend_yield_pct < 0:
        raise ValueError("dividend yield cannot be negative")
    buy = shares_for_amount(amount_pkr, price)
    yearly = buy["cost_pkr"] * dividend_yield_pct / 100
    return {
        **buy,
        "dividend_per_share_pkr": _r(price * dividend_yield_pct / 100),
        "yearly_income_pkr": _r(yearly),
        "monthly_average_pkr": _r(yearly / 12),
        "assumes": "the current dividend yield and price stay the same; dividends are not guaranteed and may be taxed",
    }


def total_return(buy_price: float, current_price: float, shares: int = 1,
                 dividends_per_share: float = 0.0, years: float | None = None) -> dict:
    """Gain or loss on a holding, with dividends, and the yearly rate (CAGR) if years are given."""
    if buy_price <= 0 or current_price <= 0 or shares <= 0:
        raise ValueError("prices and shares must be positive")
    invested = buy_price * shares
    worth = current_price * shares
    dividends = dividends_per_share * shares
    gain = worth + dividends - invested
    out = {
        "invested_pkr": _r(invested),
        "value_now_pkr": _r(worth),
        "dividends_pkr": _r(dividends),
        "gain_pkr": _r(gain),
        "return_pct": _r(gain / invested * 100),
    }
    if years and years > 0:
        out["yearly_rate_pct"] = _r(((worth + dividends) / invested) ** (1 / years) * 100 - 100)
    return out


def implied_price(eps: float, pe: float) -> dict:
    """The share price a given P/E implies: price = earnings per share x P/E."""
    if pe <= 0:
        raise ValueError("P/E must be positive")
    return {"implied_price_pkr": _r(eps * pe), "formula": f"{eps} x {pe}"}


def future_value(amount_pkr: float, yearly_rate_pct: float, years: int, monthly_addition_pkr: float = 0.0) -> dict:
    """What regular saving grows to at a fixed yearly rate (compounded monthly). An illustration, not a forecast."""
    if years <= 0 or years > 60:
        raise ValueError("years must be between 1 and 60")
    r = yearly_rate_pct / 100 / 12
    n = years * 12
    grown = amount_pkr * (1 + r) ** n
    added = monthly_addition_pkr * (((1 + r) ** n - 1) / r if r else n)
    put_in = amount_pkr + monthly_addition_pkr * n
    by_year = [_r(amount_pkr * (1 + r) ** (12 * y) + monthly_addition_pkr * ((((1 + r) ** (12 * y)) - 1) / r if r else 12 * y))
               for y in range(1, years + 1)]
    return {"final_value_pkr": _r(grown + added), "total_put_in_pkr": _r(put_in),
            "growth_pkr": _r(grown + added - put_in), "value_by_year_pkr": by_year}


CALCULATORS = {
    "shares_for_amount": shares_for_amount,
    "dividend_income": dividend_income,
    "total_return": total_return,
    "implied_price": implied_price,
    "future_value": future_value,
}
