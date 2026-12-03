import json
from datetime import datetime, timedelta, timezone
import logging
import re
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.config import get_stream_writer
from langgraph.graph.message import add_messages
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt

from ..data.provider import get_provider
from .guardrails import check_input, find_advice, ungrounded_numbers
from .prompts import REPORT_SYSTEM, REPORT_USER, REWRITE_NOTE
from .calc_agent import run_calc_agent
from .llm import get_llm
from .memory import as_text, recall, remember
from .planner import llm_plan, make_plan
from ..config import get_settings
from ..data.models import CompanySnapshot
from ..tools.metrics import METRICS, compare, compute_metrics
from ..tools.search import how_sure, search_companies
from ..store.db import get_store

logger = logging.getLogger(__name__)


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


def emit(kind: str, **data) -> None:
    """Send a live event (step, report, reset_text) to whoever is watching."""
    try:
        get_stream_writer()({"type": kind, **data})
    except Exception:
        pass  # not streaming (e.g. plain ainvoke), so just skip


def step(label: str, status: str = "running") -> None:
    emit("step", label=label, status=status)


def reply(text: str) -> dict:
    """Return the answer AND add it to the chat history."""
    return {"answer": text, "messages": [AIMessage(content=text)]}


class State(TypedDict, total=False):
    question: str
    blocked: str | None 
    intent: str    
    symbols: list[str]
    mentions: list[str]   # names as the user typed them
    focus: str
    draft: str
    problems: list[str]
    rewrites: int
    companies: Annotated[dict[str, dict], merge_dicts]
    errors: Annotated[dict[str, str], merge_dicts]
    answer: str
    attempts: Annotated[dict[str, int], merge_dicts]
    metrics: dict
    comparison: list
    user_id: str
    messages: Annotated[list[AnyMessage], add_messages]  # full chat history



GLOSSARY = {
    "p/e": "P/E (price to earnings) = share price / earnings per share. A lower P/E can mean a stock is cheaper compared to its profit.",
    "dividend": "Dividend yield = yearly dividend / share price, in %. It shows how much cash a share pays you each year.",
    "eps": "EPS (earnings per share) = profit / number of shares. It shows how much profit each share earned.",
}



def data_block(state: State) -> str:
    """Everything Gemini is allowed to use, as JSON."""
    labels = {key: label for key, label, _ in METRICS}
    years = {
        sym: (data.get("annual") or [{}])[0].get("label")
        for sym, data in state["companies"].items()
    }
    return json.dumps({
        "focus": state.get("focus") or "overall",
        "metrics": {sym: {labels[k]: v for k, v in m.items()} for sym, m in state["metrics"].items()},
        "results_year": years,  # e.g. FFC: 2025, LUCK: 2026 (different year ends)
        "leaders": {r["label"]: r["leader"] for r in state["comparison"] if r["leader"]},
        "could_not_fetch": state.get("errors", {}),
    }, indent=1)


def allowed_numbers(state: State) -> set[float]:
    """Every number the report may contain: our metrics, plus the years."""
    nums = set()
    for m in state["metrics"].values():
        nums.update(v for v in m.values() if v is not None)
    for data in state["companies"].values():
        for p in data.get("annual", []):
            nums.update(float(y) for y in re.findall(r"\d{4}", p["label"]))
    return nums


def data_as_of(state: State) -> str | None:
    """When the oldest piece of data was fetched, in Pakistan time, e.g. '3 Dec 2026, 4:30 PM PKT'."""
    times = [d.get("fetched_at") for d in state.get("companies", {}).values() if d.get("fetched_at")]
    if not times:
        return None
    oldest = min(datetime.fromisoformat(t) if isinstance(t, str) else t for t in times)
    t = oldest.astimezone(timezone(timedelta(hours=5)))
    return f"{t.day} {t:%b %Y}, {t:%I:%M %p}".replace(" 0", " ") + " PKT"


def company_cards(state: State) -> dict:
    """The parts of each company the frontend shows next to the report."""
    keep = ("symbol", "name", "sector", "quote", "annual", "quarterly", "ratios", "announcements", "sources", "missing")
    return {sym: {k: d.get(k) for k in keep} for sym, d in state.get("companies", {}).items()}


def template_report(state: State) -> str:
    """Report written by code. Used when there's no LLM, or Gemini fails."""
    lines = []
    for row in state.get("comparison", []):
        values = ", ".join(f"{s} {v}" for s, v in row["values"].items())
        leader = f" ({row['leader']} leads)" if row["leader"] else ""
        lines.append(f"- {row['label']}: {values}{leader}")
    for symbol, err in state.get("errors", {}).items():
        lines.append(f"- {symbol}: {err}")
    return "\n".join(lines)


async def guard(state: State) -> dict:
    return {
        "blocked": check_input(state["question"]),
        "messages": [HumanMessage(content=state["question"])],
    }


NAME_STOP = {"How", "What", "Is", "Are", "Should", "Compare", "Tell", "If", "I", "Add", "Which", "Who", "The", "My", "Rs", "PSX", "Hi", "Do", "Does", "And", "Or"}


async def names_in(question: str) -> list[str]:
    """Capitalised phrases that match a listed company well: 'Fauji Fertilizer', 'Engro Fertilizers'."""
    companies = await get_provider().companies()
    out = []
    for phrase in re.findall(r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*", question):
        words = [w for w in phrase.split() if w not in NAME_STOP]
        phrase = " ".join(words)
        if len(phrase) >= 3 and how_sure(search_companies(phrase, companies)) != "none" and phrase not in out:
            out.append(phrase)
    return out


async def plan(state: State) -> dict:
    step("Understanding your question")
    if state.get("user_id") and (saved := remember(state["user_id"], state["question"])):
        step("Remembered: " + "; ".join(saved), "done")
    known = await get_provider().known_symbols()
    llm = get_llm()
    if llm:
        # state["symbols"] still holds the previous question's tickers here
        result = await llm_plan(llm, state["question"], known, state.get("symbols", []))
    else:
        result = make_plan(state["question"], known)
    if not result.get("mentions") and result["intent"] not in ("chat",):
        # The rules (used when the model is down) only spot CAPITAL tickers: also try company names.
        names = await names_in(state["question"])
        if names:
            result["mentions"] = names
            if result["intent"] in ("explain", "off_topic", "compare", "company"):
                result["intent"] = "compare" if len(names) > 1 else "company"
    # New question: forget the last question's companies, errors and attempts
    result.update({
        "companies": {"__reset__": True},
        "errors": {"__reset__": True},
        "attempts": {"__reset__": True},
        "rewrites": 0,
        "problems": [],
    })
    return result


async def resolve(state: State) -> dict:
    """Turn names like 'Lucky Cemnt' into tickers. Ask the user when it's unclear."""
    step("Finding the companies")
    companies = await get_provider().companies()
    symbols, errors = [], {}

    for mention in state.get("mentions", []):
        matches = [] if mention.isupper() else search_companies(mention, companies)
        sureness = how_sure(matches) if matches else "none"
        if mention.upper() in companies and (mention.isupper() or sureness == "none"):
            # a ticker: typed in CAPITALS ("FFC"), or lowercase with no better name match ("ffc").
            # "Engro" is also a ticker, but the name search finds several Engros, so we ask.
            sym = mention.upper()
        else:
            if sureness == "none":
                errors[mention] = f"No PSX company matches '{mention}'"
                continue
            if sureness == "sure":
                sym = matches[0]["symbol"]
            else:
                # Human in the loop: pause and let the user pick
                sym = interrupt({
                    "action": "choose_company",
                    "mention": mention,
                    "options": matches[:4],
                    "message": f"Which company do you mean by '{mention}'?",
                })
                if sym not in companies:
                    errors[mention] = "Skipped"
                    continue
        if sym not in symbols:
            symbols.append(sym)

    return {"symbols": symbols, "errors": errors}


async def fetch_one(payload: dict) -> dict:
    symbol, attempt = payload["symbol"], payload["attempt"]
    step(f"Fetching {symbol}" + (f" (retry {attempt - 1})" if attempt > 1 else ""))
    try:
        snap = await get_provider().get_company(symbol)
        step(f"Fetched {symbol}", "done")
        return {
            "companies": {symbol: snap.model_dump()},
            "errors": {symbol: None},       # clear any old error
            "attempts": {symbol: attempt},
        }
    except Exception as e:  # network errors must not crash the agent either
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


async def write_report(state: State) -> dict:
    rewriting = state.get("rewrites", 0) > 0
    step("Rewriting report" if rewriting else "Writing report")
    if rewriting:
        emit("reset_text")  # tells the frontend to clear the first draft

    llm = get_llm()
    if llm is None:
        return {"draft": template_report(state)}

    feedback = REWRITE_NOTE.format(problems="\n".join(state["problems"])) if rewriting else ""
    messages = [
        ("system", REPORT_SYSTEM),
        ("human", REPORT_USER.format(question=state["question"], data=data_block(state), feedback=feedback)),
    ]
    try:
        parts = []
        async for chunk in llm.astream(messages):  # word by word, so the UI can type it out
            parts.append(chunk.text)
        return {"draft": "".join(parts)}
    except Exception as e:
        logger.warning("Report writer failed, using template: %s", e)
        return {"draft": template_report(state)}


async def check_report(state: State) -> dict:
    step("Checking every number against the data")
    problems = []
    bad = ungrounded_numbers(state["draft"], allowed_numbers(state))
    if bad:
        problems.append("These numbers are not in the DATA, remove them: " + ", ".join(bad[:10]))
    advice = find_advice(state["draft"])
    if advice:
        problems.append("Remove investment advice: " + ", ".join(advice))
    if problems:
        step(f"Found {len(problems)} problem(s)", "error")
    else:
        step("All numbers verified", "done")
    return {"problems": problems}


async def bump_rewrite(state: State) -> dict:
    return {"rewrites": state.get("rewrites", 0) + 1}


async def answer(state: State) -> dict:
    text = state["draft"]
    if state.get("problems"):
        text += "\n\n> Some figures could not be verified. Check the table."
    as_of = data_as_of(state)
    if as_of:
        text += f"\n\n_Data as of {as_of}, from the Pakistan Stock Exchange._"
    # structured data for the frontend's table and charts
    emit("report", comparison=state["comparison"], verified=not state.get("problems"), as_of=as_of,
         companies=company_cards(state))
    if state.get("user_id"):
        remember(state["user_id"], symbols={s: (c["name"] if isinstance(c, dict) else c.name) for s, c in state["companies"].items()})
    return reply(text)


CHAT_SYSTEM = """You are Diligence, a friendly research assistant for the Pakistan Stock Exchange.
This message is small talk or about the user. Reply warmly in 1 to 4 short sentences.

What you remember about this user (long-term memory):
{memory}

Rules: use their name if you know it. If they ask what you remember, list it plainly. If they just told you
something about themselves, acknowledge it and say you'll remember it. Never invent facts about them,
never quote prices or figures, and never tell anyone to buy or sell. You can offer: researching or comparing
PSX companies, calculators (dividend income, returns, savings growth), the markets heatmap, and saved notes."""


async def chat(state: State) -> dict:
    """Small talk and questions about the user, answered from long-term memory."""
    mem = recall(state["user_id"]) if state.get("user_id") else {"name": None, "facts": [], "researched": []}
    llm = get_llm()
    if llm:
        try:
            history = [m for m in state.get("messages", [])][-8:]
            msg = await llm.ainvoke([("system", CHAT_SYSTEM.format(memory=as_text(mem))), *history])
            text = msg.text if hasattr(msg, "text") else str(msg.content)
            if text.strip() and not find_advice(text):
                return reply(text.strip())
        except Exception as e:
            logging.getLogger(__name__).warning("chat fell back: %s", e)
    # without the model: say what we know, plainly
    hello = f"Hi {mem['name']}!" if mem["name"] else "Hi!"
    known = mem["facts"] + ([f"you've looked at {', '.join(mem['researched'][-5:])}"] if mem["researched"] else [])
    told = (" Here's what I remember: " + "; ".join(known) + ".") if known else ""
    return reply(f"{hello}{told} Ask me about any PSX company, compare a few, or try a calculation like “what would Rs 100,000 in FFC pay me?”")


async def explain(state: State) -> dict:
    q = state["question"].lower()
    for term, text in GLOSSARY.items():
        if term in q:
            return reply(text)
    return reply("I can explain P/E, dividend yield and EPS. Or ask me about a company, like: compare FFC and EFERT.")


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
        store = get_store()
        added = store.add_to_watchlist(state["user_id"], symbols)  # DB write AFTER interrupt()
        current = store.get_watchlist(state["user_id"])
        text = f"Added {', '.join(added)}." if added else "Those are already on your watchlist."
        return reply(f"{text} Your watchlist: {', '.join(current)}")
    return reply("Okay, I did not change your watchlist.")


async def respond(state: State) -> dict:
    """Polite reply for blocked or off-topic messages."""
    if state.get("blocked"):
        return reply(state["blocked"])
    if state.get("intent") in ("compare", "company", "watchlist_add") and not state.get("symbols"):
        missing = "; ".join(state.get("errors", {}).values()) or "No companies found"
        return reply(f"{missing}. Try the ticker, like LUCK or MEBL.")
    return reply("I only help with Pakistan Stock Exchange companies: prices, ratios, dividends and comparisons.")



def after_check_report(state: State) -> str:
    if state["problems"] and state.get("rewrites", 0) < get_settings().max_report_rewrites:
        return "bump_rewrite"
    return "answer"


def after_guard(state: State) -> str:
    return "respond" if state.get("blocked") else "plan"


async def calculator(state: State) -> dict:
    """Tool calling: Gemini picks calculators, Python does the maths."""
    llm = get_llm()
    if llm is None:
        return reply("Calculations need the AI model, which isn't configured. The Calculators page does the same maths.")
    step("Working out which calculation you need")
    return reply(await run_calc_agent(llm, state["question"], step, emit))


def after_plan(state: State):
    intent = state["intent"]
    if intent == "calculate":
        return "calculator"
    if intent == "chat":
        return "chat"
    if intent in ("compare", "company", "watchlist_add"):
        return "resolve"
    if intent == "explain":
        return "explain"
    return "respond"


def after_resolve(state: State):
    if not state["symbols"]:
        return "respond"
    if state["intent"] == "watchlist_add":
        return "confirm"
    return [Send("fetch_one", {"symbol": s, "attempt": 1}) for s in state["symbols"]]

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
builder.add_node("resolve", resolve)
builder.add_node("chat", chat)
builder.add_edge("chat", END)
builder.add_node("calculator", calculator)
builder.add_edge("calculator", END)
builder.add_conditional_edges("plan", after_plan, ["resolve", "explain", "respond", "calculator", "chat"])
builder.add_conditional_edges("resolve", after_resolve, ["fetch_one", "confirm", "respond"])
builder.add_edge("confirm", END)
builder.add_node("check", check)
builder.add_edge("fetch_one", "check")
builder.add_node("analyze", analyze)
builder.add_conditional_edges("check", after_check, ["fetch_one", "analyze"])
builder.add_node("write_report", write_report)
builder.add_node("check_report", check_report)
builder.add_node("bump_rewrite", bump_rewrite)
builder.add_edge("analyze", "write_report")
builder.add_edge("write_report", "check_report")
builder.add_conditional_edges("check_report", after_check_report, ["bump_rewrite", "answer"])
builder.add_edge("bump_rewrite", "write_report")
builder.add_edge("answer", END)
builder.add_edge("explain", END)
builder.add_edge("respond", END)

def build(checkpointer=None):
    return builder.compile(checkpointer=checkpointer)


graph = build()  # no saving; still works for scripts that don't use approval