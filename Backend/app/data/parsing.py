import re
from datetime import date, datetime

NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def parse_number(text: str | None) -> float | None:
    """'1,234.5' -> 1234.5, '(8.43)' -> -8.43, '17.0%' -> 17.0, '-' or '' -> None"""
    if text is None:
        return None
    t = str(text).replace("Rs.", "").replace("%", "").strip()
    if t in ("", "-", "--", "N/A"):
        return None
    m = NUM.search(t)
    if not m:
        return None
    value = float(m.group().replace(",", ""))
    if t.startswith("(") and t.endswith(")"):  # accounting style: (8.43) means negative
        value = -abs(value)
    return value


def parse_date(text: str | None) -> date | None:
    """'Nov 30, 2026' -> date(2026, 11, 30)"""
    if not text:
        return None
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            pass
    return None


def classify_announcement(title: str) -> str:
    t = title.lower()
    if "dividend" in t or "bonus" in t:
        return "dividend"
    if "financial result" in t or "quarterly report" in t or "annual report" in t:
        return "results"
    if "board" in t and "meeting" in t:
        return "board_meeting"
    return "other"
