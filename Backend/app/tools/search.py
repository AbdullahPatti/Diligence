import re

from rapidfuzz import fuzz, process

# words that appear in almost every name, so they don't help tell companies apart
# not "corporation": it would turn "Engro Corporation" into a perfect match for plain "Engro"
NOISE = {"limited", "ltd", "company", "co", "the", "pvt", "plc", "sample"}


def normalize(text: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()
    return " ".join(w for w in words if w not in NOISE)


def search_companies(query: str, companies: dict[str, str], limit: int = 5) -> list[dict]:
    """Best matches for a name like 'Lucky Cemnt', with a score from 0 to 100."""
    choices = {sym: normalize(name) for sym, name in companies.items()}
    results = process.extract(normalize(query), choices, scorer=fuzz.WRatio, limit=limit)
    return [{"symbol": sym, "name": companies[sym], "score": round(score)} for _, score, sym in results]


def how_sure(matches: list[dict]) -> str:
    """'sure', 'unclear' or 'none', based on the top two scores."""
    if not matches or matches[0]["score"] < 60:
        return "none"
    best = matches[0]["score"]
    second = matches[1]["score"] if len(matches) > 1 else 0
    if best >= 86 and best - second >= 8:
        return "sure"   # strong match, and clearly ahead of the next one
    return "unclear"    # e.g. 'Engro' matches several Engro companies equally well
