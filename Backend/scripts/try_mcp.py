"""Start the MCP server as a separate process and talk to it over stdio, like Claude or Cursor would."""

import asyncio
import os
import sys
from pathlib import Path

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

BACKEND = Path(__file__).resolve().parent.parent


async def main():
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server"], cwd=str(BACKEND),
                                   env={**os.environ, "DATA_MODE": "live"})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        print("Tools:", [t.name for t in (await session.list_tools()).tools])
        r = await session.call_tool("search_companies", {"query": "Lucky Cemnt"})
        print("\nsearch_companies('Lucky Cemnt'):", r.content[0].text[:160])
        r = await session.call_tool("compare_companies", {"symbols": ["LUCK", "MLCF"]})
        print("\ncompare_companies(LUCK, MLCF):", r.content[0].text[:400])


asyncio.run(main())
