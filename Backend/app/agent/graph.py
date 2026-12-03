from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from ..data.provider import DataError, FixtureProvider
from .guardrails import check_input
from .planner import make_plan


def merge_dicts(old: dict | None, new: dict | None) -> dict:
    return {**(old or {}), **(new or {})}


class State(TypedDict, total=False):
    question: str
    blocked: str | None 
    intent: str    
    symbols: list[str]
    companies: Annotated[dict[str, dict], merge_dicts]
    errors: Annotated[dict[str, str], merge_dicts]
    answer: str


provider = FixtureProvider(delay=1.0)

GLOSSARY = {
    "p/e": "P/E (price to earnings) = share price / earnings per share. A lower P/E can mean a stock is cheaper compared to its profit.",
    "dividend": "Dividend yield = yearly dividend / share price, in %. It shows how much cash a share pays you each year.",
    "eps": "EPS (earnings per share) = profit / number of shares. It shows how much profit each share earned.",
}



async def guard(state: State) -> dict:
    return {"blocked": check_input(state["question"])}


async def plan(state: State) -> dict:
    known = await provider.known_symbols()
    return make_plan(state["question"], known)


async def fetch_one(payload: dict) -> dict:
    symbol = payload["symbol"]
    try:
        snap = await provider.get_company(symbol)
        return {"companies": {symbol: snap.model_dump()}}
    except DataError as e:
        return {"errors": {symbol: str(e)}}


async def answer(state: State) -> dict:
    lines = []
    for symbol, c in state.get("companies", {}).items():
        q = c["quote"]
        lines.append(f"{symbol}: price {q['price']}, P/E {q['pe_ttm']}, dividend yield {q['dividend_yield']}%")
    for symbol, err in state.get("errors", {}).items():
        lines.append(f"{symbol}: {err}")
    return {"answer": "\n".join(lines)}


async def explain(state: State) -> dict:
    q = state["question"].lower()
    for term, text in GLOSSARY.items():
        if term in q:
            return {"answer": text}
    return {"answer": "I can explain P/E, dividend yield and EPS. Or ask me about a company, like: compare FFC and EFERT."}


async def respond(state: State) -> dict:
    """Polite reply for blocked or off-topic messages."""
    if state.get("blocked"):
        return {"answer": state["blocked"]}
    return {"answer": "I only help with Pakistan Stock Exchange companies: prices, ratios, dividends and comparisons."}



def after_guard(state: State) -> str:
    return "respond" if state.get("blocked") else "plan"


def after_plan(state: State):
    intent = state["intent"]
    if intent in ("compare", "company"):
        return [Send("fetch_one", {"symbol": s}) for s in state["symbols"]]
    if intent == "explain":
        return "explain"
    return "respond"



builder = StateGraph(State)
for name, fn in [("guard", guard), ("plan", plan), ("fetch_one", fetch_one),
                 ("answer", answer), ("explain", explain), ("respond", respond)]:
    builder.add_node(name, fn)

builder.add_edge(START, "guard")
builder.add_conditional_edges("guard", after_guard, ["respond", "plan"])
builder.add_conditional_edges("plan", after_plan, ["fetch_one", "explain", "respond"])
builder.add_edge("fetch_one", "answer")
builder.add_edge("answer", END)
builder.add_edge("explain", END)
builder.add_edge("respond", END)

graph = builder.compile()