from ..data.models import CompanySnapshot

# key, label, and which direction is "better" (None = no winner, e.g. price)
METRICS = [
    ("price", "Share price (PKR)", None),
    ("pe_ttm", "P/E", "lower"),
    ("dividend_yield", "Dividend yield (%)", "higher"),
    ("sales_growth_pct", "Sales growth (%)", "higher"),
    ("profit_growth_pct", "Profit growth (%)", "higher"),
    ("net_margin_pct", "Net profit margin (%)", "higher"),
]


def growth(new: float | None, old: float | None) -> float | None:
    """Percentage change from old to new. None if we can't calculate it."""
    if new is None or old is None or old == 0:
        return None
    return round((new - old) / abs(old) * 100, 2)


def compute_metrics(snap: CompanySnapshot) -> dict[str, float | None]:
    latest = snap.annual[0] if len(snap.annual) >= 1 else None
    previous = snap.annual[1] if len(snap.annual) >= 2 else None

    net_margin = None
    if latest and latest.sales and latest.profit_after_tax is not None:
        net_margin = round(latest.profit_after_tax / latest.sales * 100, 2)

    return {
        "price": snap.quote.price,
        "pe_ttm": snap.quote.pe_ttm,
        "dividend_yield": snap.quote.dividend_yield,
        "sales_growth_pct": growth(latest.sales, previous.sales) if latest and previous else None,
        "profit_growth_pct": growth(latest.profit_after_tax, previous.profit_after_tax) if latest and previous else None,
        "net_margin_pct": net_margin,
    }


def compare(metrics: dict[str, dict]) -> list[dict]:
    """For each metric: every company's value, and which company leads."""
    rows = []
    for key, label, better in METRICS:
        values = {symbol: m.get(key) for symbol, m in metrics.items()}
        present = {s: v for s, v in values.items() if v is not None}

        leader = None
        if better and len(present) >= 2:
            if key == "pe_ttm":
                present = {s: v for s, v in present.items() if v > 0}  # negative P/E = losses, not "cheap"
            if present:
                pick = max if better == "higher" else min
                leader = pick(present, key=present.get)

        rows.append({"key": key, "label": label, "values": values, "leader": leader})
    return rows
