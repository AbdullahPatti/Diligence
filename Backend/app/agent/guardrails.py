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