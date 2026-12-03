"""Diligence's PSX tools as an MCP server, for Claude Desktop, Claude Code or Cursor.

Run it:      python -m app.mcp_server
Connect it:  see README section "Use from Claude or Cursor".

Tools: research (search, company, compare, prices, market movers), calculators (the same Python as the
web app), exports (CSV/Markdown files written to Backend/exports/) and records (saved notes).
Notes are stored for the user in DILIGENCE_USER (default "mcp_local"), so they also show in the web app
if you set it to your browser's user id.
"""

import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `python app/mcp_server.py` works too

from mcp.server import MCPServer

from app.config import get_settings
from app.data.provider import get_provider
from app.tools.metrics import compare, compute_metrics
from app.tools.calculators import CALCULATORS
from app.tools.exports import comparison_csv, note_markdown, to_csv
from app.tools.search import search_companies as fuzzy_search

EXPORT_DIR = Path(__file__).resolve().parent.parent / "exports"
MCP_USER = os.environ.get("DILIGENCE_USER", "mcp_local")

get_settings()

server = MCPServer(
    name="diligence-psx",
    instructions=(
        "Data tools for companies listed on the Pakistan Stock Exchange (PSX). "
        "Use search_companies first when you only have a company name. Money values are in PKR thousands. "
        "Present the numbers as data, not as advice to buy or sell."
    ),
)


@server.tool()
async def search_companies(query: str) -> list[dict]:
    """Find PSX tickers by company name, typos allowed. Example: 'Lucky Cemnt' -> LUCK.
    Returns up to 8 matches with a score from 0 to 100."""
    return fuzzy_search(query, await get_provider().companies(), limit=8)


@server.tool()
async def get_company(symbol: str) -> dict:
    """Everything we know about one PSX company: price, P/E, dividend yield, market cap (PKR thousands),
    yearly and quarterly results, ratios, recent announcements, sources and any missing fields."""
    snap = await get_provider().get_company(symbol.upper())
    data = snap.model_dump(mode="json")
    data["metrics"] = compute_metrics(snap)
    return data


@server.tool()
async def compare_companies(symbols: list[str]) -> dict:
    """Compare 2 to 6 PSX companies on price, P/E, dividend yield, sales growth, profit growth and net margin.
    Every number is calculated in Python, never estimated. Each row names the company that leads."""
    symbols = [s.upper() for s in symbols][:6]
    provider = get_provider()
    metrics, errors = {}, {}
    for s in symbols:
        try:
            metrics[s] = compute_metrics(await provider.get_company(s))
        except Exception as e:
            errors[s] = str(e)
    return {"comparison": compare(metrics), "errors": errors}


@server.tool()
async def get_price_history(symbol: str, days: int = 90) -> list[dict]:
    """Daily closing prices, oldest first, for up to 5 years (days 7 to 1825)."""
    provider = get_provider()
    if not hasattr(provider, "get_prices"):
        return []
    days = max(7, min(days, 1825))
    return [p.model_dump(mode="json") for p in await provider.get_prices(symbol.upper(), days)]


@server.tool()
async def market_movers(limit: int = 10) -> dict:
    """Today's biggest gainers and losers on the PSX, and the average move per sector."""
    provider = get_provider()
    if not hasattr(provider, "market"):
        return {}
    rows = [r for r in await provider.market() if r["change_pct"] is not None and r["price"]]
    rows.sort(key=lambda r: r["change_pct"])
    sectors: dict[str, list[float]] = {}
    for r in rows:
        sectors.setdefault(r["sector"] or "Other", []).append(r["change_pct"])
    return {
        "gainers": rows[::-1][:limit], "losers": rows[:limit],
        "sectors": sorted(({"sector": k, "avg_change_pct": round(sum(v) / len(v), 2), "companies": len(v)}
                           for k, v in sectors.items()), key=lambda x: -x["avg_change_pct"]),
    }


# ----- calculators: exact arithmetic, never estimated -----

def _add_calculator(name, fn):
    server.add_tool(fn, name=name, description=fn.__doc__)


for _name, _fn in CALCULATORS.items():
    _add_calculator(_name, _fn)


# ----- exports: real files you can open in Excel or Notion -----

def _write(name: str, text: str) -> dict:
    EXPORT_DIR.mkdir(exist_ok=True)
    path = EXPORT_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{name}"
    path.write_text(text, encoding="utf-8")
    return {"file": str(path), "preview": text[:600]}


@server.tool()
async def export_comparison_csv(symbols: list[str]) -> dict:
    """Write a comparison of 2 to 6 companies to a CSV file. Returns the file path and a preview."""
    data = await compare_companies(symbols)
    return _write(f"compare-{'-'.join(s.upper() for s in symbols[:6]).lower()}.csv", comparison_csv(data["comparison"]))


@server.tool()
async def export_watchlist_csv() -> dict:
    """Write the saved watchlist (for DILIGENCE_USER) with today's numbers to a CSV file."""
    from app.store.db import get_store
    symbols = set(await asyncio.to_thread(get_store().get_watchlist, MCP_USER))
    rows = [r for r in await get_provider().market() if r["symbol"] in symbols] if hasattr(get_provider(), "market") else []
    return _write("watchlist.csv", to_csv(rows, ["symbol", "name", "sector", "price", "change_pct", "pe", "dividend_yield"]))


# ----- records: saved research notes -----

@server.tool()
async def save_note(title: str, body: str, symbols: list[str] | None = None) -> dict:
    """Save a research note (Markdown) so it can be found later, here or in the Diligence web app."""
    from app.store.db import get_store
    note = await asyncio.to_thread(get_store().save_note, MCP_USER, title, body, [s.upper() for s in symbols or []])
    return {"id": note["id"], "saved": True}


@server.tool()
async def list_notes() -> list[dict]:
    """Saved research notes, newest first."""
    from app.store.db import get_store
    rows = await asyncio.to_thread(get_store().list_notes, MCP_USER)
    return [{"id": r["id"], "title": r["title"], "symbols": r["symbols"], "created_at": r["created_at"].isoformat()} for r in rows]


@server.tool()
async def export_note_markdown(note_id: str) -> dict:
    """Write one saved note to a Markdown file."""
    from app.store.db import get_store
    note = await asyncio.to_thread(get_store().get_note, MCP_USER, note_id)
    if not note:
        return {"error": "No note with that id"}
    return _write(f"note-{note_id[:8]}.md", note_markdown(note))


# ----- long-term memory -----

@server.tool()
async def recall_memory() -> dict:
    """What Diligence remembers about the user (DILIGENCE_USER): name, interests, goals, companies researched."""
    from app.agent.memory import recall
    return await asyncio.to_thread(recall, MCP_USER)


@server.tool()
async def remember_fact(fact: str) -> dict:
    """Save one fact about the user for later, e.g. 'Prefers dividend-paying stocks'."""
    from app.store.db import get_store
    await asyncio.to_thread(get_store().add_memory, MCP_USER, "fact", fact)
    return {"remembered": fact}


if __name__ == "__main__":
    server.run("stdio")
