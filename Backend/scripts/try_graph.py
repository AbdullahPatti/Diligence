import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # loads .env, which turns on LangSmith
from app.agent.graph import graph

get_settings()


async def main():
    result = await graph.ainvoke({"question": "Compare FFC and EFERT and NOPE"})
    print("Symbols found:", result["symbols"])
    print("Errors:", result["errors"])
    print("\nAnswer:\n" + result["answer"])


asyncio.run(main())