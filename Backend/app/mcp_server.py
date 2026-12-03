"""Diligence's PSX tools as an MCP server, for Claude Desktop, Claude Code or Cursor.

Run it:      python -m app.mcp_server
Connect it:  see README section "Use from Claude or Cursor".

Read-only on purpose: no watchlist changes, nothing that needs a user.
Same provider, same maths and same search as the web app, so answers match.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `python app/mcp_server.py` works too

from mcp.server import MCPServer

from app.config import get_settings
from app.data.provider import get_provider
from app.tools.metrics import compare, compute_metrics
from app.tools.search import search_companies as fuzzy_search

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


if __name__ == "__main__":
    server.run("stdio")
