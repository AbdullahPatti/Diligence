import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.agent.graph import graph

get_settings()


async def main():
    start = time.perf_counter()
    r = await graph.ainvoke({"question": "Compare FFC and EFERT and NOPE"})
    took = time.perf_counter() - start
    print("Attempts:", r["attempts"])
    print("Errors:  ", r.get("errors"))
    print(f"Took {took:.1f}s\n")
    print(r["answer"])


asyncio.run(main())