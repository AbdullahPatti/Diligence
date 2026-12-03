"""Long-term memory: facts a user tells us, plus the companies they research.

Saved per account, shown (and deletable) on the Library page, and given to the model so it can
greet people by name and connect answers to what they care about.
"""

import logging
import re

log = logging.getLogger(__name__)

NAME = re.compile(r"\b(?:my name is|i am called|i'm called|call me)\s+([A-Z][\w'-]{1,30}(?:\s+[A-Z][\w'-]{1,30})?)", re.I)
INTEREST = re.compile(r"\bi(?:'m| am)?\s+(?:really\s+)?(?:interested in|into|like|love|follow|invest in|focus on)\s+([^.!?\n]{3,80})", re.I)
REMEMBER = re.compile(r"\bremember(?: that)?\s+([^.!?\n]{4,200})", re.I)
GOAL = re.compile(r"\bi(?:'m| am)\s+(?:saving|investing|planning)\s+(?:for|to)\s+([^.!?\n]{3,120})", re.I)
NOT_NAMES = {"interested", "into", "new", "looking", "saving", "investing", "a", "an", "the", "not"}


def extract(question: str) -> list[tuple[str, str]]:
    """Facts worth keeping from one message: [(kind, fact)]."""
    out = []
    if (m := NAME.search(question)) and m.group(1).split()[0].lower() not in NOT_NAMES:
        out.append(("name", m.group(1).strip().title()))
    if m := INTEREST.search(question):
        out.append(("interest", f"Interested in {m.group(1).strip()}"))
    if m := GOAL.search(question):
        out.append(("fact", f"Investing for {m.group(1).strip()}"))
    if (m := REMEMBER.search(question)) and "?" not in m.group(0) and not m.group(1).lower().startswith(("about", "me", "what")):
        out.append(("fact", m.group(1).strip()))
    return out


def remember(user_id: str, question: str = "", symbols: dict[str, str] | None = None) -> list[str]:
    """Save new facts. Never breaks a chat: memory is a bonus, not a dependency."""
    from ..store.db import get_store
    saved = []
    try:
        store = get_store()
        for kind, fact in extract(question):
            store.add_memory(user_id, kind, fact)
            saved.append(fact)
        for sym, name in (symbols or {}).items():
            store.add_memory(user_id, "interest", f"Researched {sym} ({name})")
    except Exception as e:  # no database in some tests
        log.warning("memory not saved: %s", e)
    return saved


def recall(user_id: str) -> dict:
    """{'name': str|None, 'facts': [...], 'researched': [...]} for this user."""
    from ..store.db import get_store
    try:
        rows = get_store().list_memories(user_id)
    except Exception:
        rows = []
    name = next((r["fact"] for r in rows if r["kind"] == "name"), None)
    researched = [r["fact"].removeprefix("Researched ") for r in rows if r["fact"].startswith("Researched ")]
    facts = [r["fact"] for r in rows if r["kind"] != "name" and not r["fact"].startswith("Researched ")]
    return {"name": name, "facts": facts, "researched": researched[-12:]}


def as_text(mem: dict) -> str:
    lines = []
    if mem["name"]:
        lines.append(f"Name: {mem['name']}")
    lines += [f"- {f}" for f in mem["facts"]]
    if mem["researched"]:
        lines.append("Companies they have researched: " + ", ".join(mem["researched"]))
    return "\n".join(lines) or "Nothing yet."
