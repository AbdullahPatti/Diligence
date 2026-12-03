"""Tool calling: Gemini decides which calculator to use; Python does the maths.

    "If I put Rs 100,000 into FFC, what dividends would I get?"
      -> get_quote("FFC") -> dividend_income(100000, 576.73, 9.24) -> answer

Gemini never computes a number itself. Every number in its final answer must appear in a tool
result or the question, or we fall back to a plain summary of the tool results.
"""

import json

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool

from ..data.provider import get_provider
from ..tools import calculators as calc
from ..tools.search import how_sure, search_companies
from .guardrails import find_advice, ungrounded_numbers
from .llm import bind

MAX_STEPS = 5

CALC_SYSTEM = """You help people do investment arithmetic for Pakistan Stock Exchange companies.

Rules:
1. Never do arithmetic yourself. Always call a tool, and only quote numbers that tools returned or the user gave.
2. To get a company's price, dividend yield, P/E or EPS, call get_quote first (it accepts names or tickers).
3. Never tell the user to buy, sell or hold. Explain what the numbers mean, and mention the tool's assumptions.
4. Answer in 2 to 5 short sentences of plain English. Money is in Pakistani rupees (Rs).
"""

PRETTY = {
    "get_quote": "Looking up the latest price",
    "shares_for_amount": "Calculating how many shares",
    "dividend_income": "Calculating dividend income",
    "total_return": "Calculating total return",
    "implied_price": "Calculating the implied price",
    "future_value": "Projecting growth",
}


async def get_quote(company: str) -> dict:
    """Latest price, P/E, dividend yield and latest yearly EPS for a PSX company. Accepts a ticker or a name."""
    provider = get_provider()
    companies = await provider.companies()
    symbol = company.upper()
    if symbol not in companies:
        matches = search_companies(company, companies)
        if how_sure(matches) == "none":
            return {"error": f"No PSX company matches '{company}'"}
        symbol = matches[0]["symbol"]
    snap = await provider.get_company(symbol)
    return {
        "symbol": symbol, "name": snap.name,
        "price_pkr": snap.quote.price, "pe": snap.quote.pe_ttm,
        "dividend_yield_pct": snap.quote.dividend_yield,
        "eps_latest_year": snap.annual[0].eps if snap.annual else None,
        "latest_year": snap.annual[0].label if snap.annual else None,
    }


TOOLS = [StructuredTool.from_function(coroutine=get_quote, name="get_quote", description=get_quote.__doc__)] + [
    StructuredTool.from_function(func=fn, name=name, description=fn.__doc__) for name, fn in calc.CALCULATORS.items()
]
BY_NAME = {t.name: t for t in TOOLS}


def _numbers(obj) -> set[float]:
    out = set()
    if isinstance(obj, dict):
        for v in obj.values():
            out |= _numbers(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _numbers(v)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.add(float(obj))
    return out


def summary(results: list[dict]) -> str:
    """Plain fallback answer: the last calculation, spelled out by code."""
    if not results:
        return "I couldn't run that calculation. Try the Calculators page, or give me a company and an amount."
    last = results[-1]
    lines = [f"**{PRETTY.get(last['tool'], last['tool'])}** ({last['tool']}):"]
    for k, v in last["result"].items():
        if not isinstance(v, list):
            lines.append(f"- {k.replace('_', ' ')}: {v}")
    return "\n".join(lines)


async def run_calc_agent(llm, question: str, step, emit) -> str:
    """Let the model call tools until it can answer. Returns the checked answer text."""
    model = bind(llm, "bind_tools", TOOLS)
    messages = [SystemMessage(CALC_SYSTEM), HumanMessage(question)]
    results: list[dict] = []

    for _ in range(MAX_STEPS):
        ai: AIMessage = await model.ainvoke(messages)
        messages.append(ai)
        if not ai.tool_calls:
            break
        for call in ai.tool_calls:
            tool = BY_NAME.get(call["name"])
            step(PRETTY.get(call["name"], call["name"]))
            try:
                result = await tool.ainvoke(call["args"]) if tool else {"error": "unknown tool"}
            except Exception as e:  # bad arguments, e.g. a negative amount
                result = {"error": str(e)}
            if "error" not in result:
                results.append({"tool": call["name"], "args": call["args"], "result": result})
                emit("tool", name=call["name"], label=PRETTY.get(call["name"], call["name"]), args=call["args"], result=result)
            messages.append(ToolMessage(json.dumps(result, default=str), tool_call_id=call["id"]))
    else:
        return summary(results)

    text = ai.text or ""
    allowed = _numbers([r["result"] for r in results]) | _numbers([r["args"] for r in results])
    allowed |= {float(n.replace(",", "")) for n in __import__("re").findall(r"\d[\d,]*(?:\.\d+)?", question)}
    if not text.strip() or ungrounded_numbers(text, allowed) or find_advice(text):
        step("Answer failed the number check, showing the raw calculation", "error")
        return summary(results)
    step("All numbers verified", "done")
    return text
