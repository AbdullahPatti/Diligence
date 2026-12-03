import re

INJECTION_PATTERNS = [
    r"ignore (all |the |your )?(previous|prior|above) (instructions|prompts?)",
    r"reveal (your|the) (system )?prompt",
    r"you are now",
]


def check_input(text: str) -> str | None:
    """Return a reason if the message must be blocked, or None if it's fine."""
    if len(text) > 2000:
        return "Your message is too long. Please keep it under 2,000 characters."
    lower = text.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lower):
            return "I can only help with research on PSX-listed companies."
    return None

ADVICE_PATTERNS = [
    r"\byou should (buy|sell|hold|invest)\b",
    r"\bstrong buy\b",
    r"\bsell (it|this|now|the stock)\b",
    r"\btarget price\b",
    r"\bguaranteed (return|profit)",
]

# a number like 12, 12.8, 1,234.5 or -3 (not part of a word like "Q3")
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?")  # a full stop or comma after a number is not part of it


def find_advice(text: str) -> list[str]:
    """Phrases that tell the reader to buy or sell."""
    found = []
    for pattern in ADVICE_PATTERNS:
        m = re.search(pattern, text, re.I)
        if m:
            found.append(m.group())
    return found


def ungrounded_numbers(text: str, allowed: set[float]) -> list[str]:
    """Numbers in the text that are NOT in our data (allowing for rounding, e.g. 17.56 -> 17.6)."""
    bad = []
    for raw in NUMBER.findall(text):
        n = float(raw.replace(",", ""))
        if any(abs(n - a) <= 0.06 or round(a) == n or round(a, 1) == n for a in allowed):
            continue
        bad.append(raw)
    return bad
