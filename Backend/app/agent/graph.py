from typing import Annotated, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt

from ..data.provider import DataError, FixtureProvider
from .guardrails import check_input
from .planner import make_plan
from ..config import get_settings
from ..data.models import CompanySnapshot
from ..tools.metrics import compare, compute_metrics


def merge_dicts(old: dict | None, new: dict | None) -> dict:
    """Merge parallel results.
    - {"__reset__": True, ...} means: forget the old values first
    - a value of None means: delete that key
    """
    new = new or {}
    result = {} if new.get("__reset__") else dict(old or {})
    for key, value in new.items():
        if key == "__reset__":
            continue
        if value is None:
            result.pop(key, None)
        else:
            result[key] = value
    return result


def step(label: str, status: str = "running") -> None:
    """Send a live progress message to whoever is watching the run."""
    try:
        get_stream_writer()({"type": "step", "label": label, "status": status})
    except Exception:
        pass  # not streaming (e.g. plain ainvoke), so just skip


class State(TypedDict, total=False):
    question: str
    blocked: str | None 
    intent: str    
    symbols: list[str]
    companies: Annotated[dict[str, dict], merge_dicts]
    errors: Annotated[dict[str, str], merge_dicts]
    answer: str
    attempts: Annotated[dict[str, int], merge_dicts]
    metrics: dict
    comparison: list
    watchlist: list[str]


provider = FixtureProvider(delay=1.0, fail_first={"EFERT"})

GLOSSARY = {
    "p/e": "P/E (price to earnings) = share price / earnings per share. A lower P/E can mean a stock is cheaper compared to its profit.",
    "dividend": "Dividend yield = yearly dividend / share price, in %. It shows how much cash a share pays you each year.",
    "eps": "EPS (earnings per share) = profit / number of shares. It shows how much profit each share earned.",
}



async def guard(state: State) -> dict:
    return {"blocked": check_input(state["question"])}


async def plan(state: State) -> dict:
    step("Understanding your question")
    known = await provider.known_symbols()
    result = make_plan(state["question"], known)
    # New question: forget the last question's companies, errors and attempts
    result.update({
        "companies": {"__reset__": True},
        "errors": {"__reset__": True},
        "attempts": {"__reset__": True},
    })
    return result


async def fetch_one(payload: dict) -> dict:
    symbol, attempt = payload["symbol"], payload["attempt"]
    step(f"Fetching {symbol}" + (f" (retry {attempt - 1})" if attempt > 1 else ""))
    try:
        snap = await provider.get_company(symbol)
        step(f"Fetched {symbol}", "done")
        return {
            "companies": {symbol: snap.model_dump()},
            "errors": {symbol: None},       # clear any old error
            "attempts": {symbol: attempt},
        }
    except DataError as e:
        step(f"Could not fetch {symbol}", "error")
        return {"errors": {symbol: str(e)}, "attempts": {symbol: attempt}}

async def check(state: State) -> dict:
    return {}

async def analyze(state: State) -> dict:
    step("Calculating ratios")
    metrics = {
        symbol: compute_metrics(CompanySnapshot.model_validate(data))
        for symbol, data in state.get("companies", {}).items()
    }
    return {"metrics": metrics, "comparison": compare(metrics)}


async def answer(state: State) -> dict:
    lines = []
    for row in state.get("comparison", []):
        values = ", ".join(f"{s} {v}" for s, v in row["values"].items())
        leader = f"  -> {row['leader']} leads" if row["leader"] else ""
        lines.append(f"{row['label']}: {values}{leader}")
    for symbol, err in state.get("errors", {}).items():
        lines.append(f"{symbol}: {err}")
    return {"answer": "\n".join(lines)}


async def explain(state: State) -> dict:
    q = state["question"].lower()
    for term, text in GLOSSARY.items():
        if term in q:
            return {"answer": text}
    return {"answer": "I can explain P/E, dividend yield and EPS. Or ask me about a company, like: compare FFC and EFERT."}


async def confirm(state: State) -> dict:
    """Pause and ask the user before changing their watchlist."""
    symbols = state["symbols"]

    # The graph STOPS here. Whatever is passed to resume becomes `decision`.
    decision = interrupt({
        "action": "add_to_watchlist",
        "symbols": symbols,
        "message": f"Add {', '.join(symbols)} to your watchlist?",
    })

    if decision == "approve":
        new_list = sorted(set(state.get("watchlist", [])) | set(symbols))
        return {"watchlist": new_list, "answer": f"Added {', '.join(symbols)}. Your watchlist: {', '.join(new_list)}"}
    return {"answer": "Okay, I did not change your watchlist."}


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
        return [Send("fetch_one", {"symbol": s, "attempt": 1}) for s in state["symbols"]]
    if intent == "watchlist_add":
        return "confirm"
    if intent == "explain":
        return "explain"
    return "respond"

def after_check(state: State):
    """Retry companies that failed and still have tries left. Otherwise, move on."""
    max_tries = get_settings().max_fetch_attempts
    companies = state.get("companies", {})
    attempts = state.get("attempts", {})

    retry = [s for s in state["symbols"] if s not in companies and attempts.get(s, 0) < max_tries]
    if retry:
        return [Send("fetch_one", {"symbol": s, "attempt": attempts[s] + 1}) for s in retry]
    return "analyze"



builder = StateGraph(State)
for name, fn in [("guard", guard), ("plan", plan), ("fetch_one", fetch_one),
                 ("answer", answer), ("explain", explain), ("respond", respond)]:
    builder.add_node(name, fn)

builder.add_edge(START, "guard")
builder.add_conditional_edges("guard", after_guard, ["respond", "plan"])
builder.add_node("confirm", confirm)
builder.add_conditional_edges("plan", after_plan, ["fetch_one", "explain", "respond", "confirm"])
builder.add_edge("confirm", END)
builder.add_node("check", check)
builder.add_edge("fetch_one", "check")
builder.add_node("analyze", analyze)
builder.add_conditional_edges("check", after_check, ["fetch_one", "analyze"])
builder.add_edge("analyze", "answer")
builder.add_edge("answer", END)
builder.add_edge("explain", END)
builder.add_edge("respond", END)

def build(checkpointer=None):
    return builder.compile(checkpointer=checkpointer)


graph = build()  # no saving; still works for scripts that don't use approval