import re

FINANCE_WORDS = re.compile(
    r"\b(stock|share|psx|dividend|eps|p/?e|profit|sales|margin|ratio|company|sector|market|price|yield)\b",
    re.I,
)

WATCHLIST_ADD = re.compile(r"\b(add|put|save)\b.*\bwatch\s?list\b", re.I)


def make_plan(question: str, known: set[str]) -> dict:
    """Decide what kind of question this is, and which companies it mentions."""
    words = re.findall(r"[A-Za-z]{2,8}", question)
    symbols = []
    for w in words:
        if w.upper() in known and w.upper() not in symbols:
            symbols.append(w.upper())

    if symbols and WATCHLIST_ADD.search(question):
        return {"intent": "watchlist_add", "symbols": symbols}

    if len(symbols) >= 2:
        return {"intent": "compare", "symbols": symbols}
    if len(symbols) == 1:
        return {"intent": "company", "symbols": symbols}
    if FINANCE_WORDS.search(question):
        return {"intent": "explain", "symbols": []}
    return {"intent": "off_topic", "symbols": []}