import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

FINANCE_WORDS = re.compile(
    r"\b(stock|share|psx|dividend|eps|p/?e|profit|sales|margin|ratio|company|sector|market|price|yield)\b",
    re.I,
)

WATCHLIST_ADD = re.compile(r"\b(add|put|save)\b.*\bwatch\s?list\b", re.I)


def make_plan(question: str, known: set[str]) -> dict:
    """Decide what kind of question this is, and which companies it mentions."""
    words = re.findall(r"[A-Za-z]{2,8}", question)
    if len(known) > 50:
        words = [w for w in words if w.isupper()]  # live mode: only accept tickers typed in CAPITALS
    symbols = []
    for w in words:
        if w.upper() in known and w.upper() not in symbols:
            symbols.append(w.upper())

    if symbols and WATCHLIST_ADD.search(question):
        return {"intent": "watchlist_add", "mentions": symbols}

    if len(symbols) >= 2:
        return {"intent": "compare", "mentions": symbols}
    if len(symbols) == 1:
        return {"intent": "company", "mentions": symbols}
    if FINANCE_WORDS.search(question):
        return {"intent": "explain", "mentions": []}
    return {"intent": "off_topic", "mentions": []}


class Plan(BaseModel):
    """The form Gemini must fill in."""
    intent: Literal["compare", "company", "explain", "watchlist_add", "off_topic"]
    companies: list[str] = Field(
        default_factory=list,
        description="Company names or tickers EXACTLY as the user wrote them, e.g. 'Lucky Cemnt', 'FFC'",
    )
    focus: str = Field(default="", description="What the user cares about, e.g. dividends, growth")


PLANNER_PROMPT = """You plan requests for a Pakistan Stock Exchange research assistant.

Pick one intent:
- compare: two or more companies
- company: one company
- explain: a general finance question with no specific company
- watchlist_add: the user wants to add stocks to their watchlist
- off_topic: anything not about PSX, stocks or company finances

Copy company names or tickers exactly as the user wrote them. Do NOT convert names to tickers.
If the user says "also", "too", "them" or "it", include the companies from the previous question: {previous}
"""


async def llm_plan(llm, question: str, known: set[str], previous: list[str]) -> dict:
    try:
        planner = llm.with_structured_output(Plan)  # forces the reply into the Plan form
        plan: Plan = await planner.ainvoke([
            ("system", PLANNER_PROMPT.format(previous=previous or "none")),
            ("human", question),
        ])
    except Exception as e:
        logger.warning("LLM planner failed, using rules: %s", e)
        return make_plan(question, known)

    mentions = [c.strip() for c in plan.companies if c.strip()]
    if plan.intent in ("compare", "company", "watchlist_add") and not mentions:
        return make_plan(question, known)
    intent = plan.intent
    if intent in ("compare", "company"):
        intent = "compare" if len(mentions) > 1 else "company"
    return {"intent": intent, "mentions": mentions, "focus": plan.focus}
