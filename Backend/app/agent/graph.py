import re
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from ..data.provider import DataError, FixtureProvider


# REDUCER: tells LangGraph how to combine results from parallel branches
def merge_dicts(old: dict | None, new: dict | None) -> dict:
    return {**(old or {}), **(new or {})}


class State(TypedDict, total=False):
    question: str
    symbols: list[str]
    companies: Annotated[dict[str, dict], merge_dicts]  # merged, not replaced
    errors: Annotated[dict[str, str], merge_dicts]
    answer: str


provider = FixtureProvider(delay=1.0)  # 1 second per company, to see parallel speed


async def understand(state: State) -> dict:
    symbols = re.findall(r"\b[A-Z]{2,8}\b", state["question"])
    return {"symbols": symbols}


def fan_out(state: State):
    """Decide what runs next: one fetch_one per company, all in parallel."""
    if not state["symbols"]:
        return "answer"  # nothing to fetch, go straight to the answer
    return [Send("fetch_one", {"symbol": s}) for s in state["symbols"]]


async def fetch_one(payload: dict) -> dict:
    """Fetch ONE company. Gets the Send payload, not the whole state."""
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
    if not lines:
        lines.append("I couldn't find any tickers. Try: Compare FFC and EFERT")
    return {"answer": "\n".join(lines)}


builder = StateGraph(State)
builder.add_node("understand", understand)
builder.add_node("fetch_one", fetch_one)
builder.add_node("answer", answer)

builder.add_edge(START, "understand")
builder.add_conditional_edges("understand", fan_out, ["fetch_one", "answer"])
builder.add_edge("fetch_one", "answer")
builder.add_edge("answer", END)

graph = builder.compile()