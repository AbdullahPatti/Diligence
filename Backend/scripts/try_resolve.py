import asyncio
import os
import sys
from pathlib import Path

os.environ["DATA_MODE"] = "live"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langgraph.types import Command

from app.agent.checkpoint import open_checkpointer
from app.agent.graph import build
from app.config import get_settings

get_settings()


async def ask(graph, config, inp):
    r = await graph.ainvoke(inp, config)
    while "__interrupt__" in r:  # the agent is asking us something
        q = r["__interrupt__"][0].value
        print("\nAGENT ASKS:", q["message"])
        for i, o in enumerate(q["options"], 1):
            print(f"  {i}. {o['symbol']}  {o['name']}  (score {o['score']})")
        pick = q["options"][int(input("Pick a number: ")) - 1]["symbol"]
        r = await graph.ainvoke(Command(resume=pick), config)
    print("\nRESOLVED:", r.get("symbols"), "| errors:", r.get("errors"))
    print(r["answer"][:400], "...")


async def main():
    async with open_checkpointer() as saver:
        graph = build(saver)
        await ask(graph, {"configurable": {"thread_id": "resolve-1"}},
                  {"question": "Compare Lucky Cemnt and Meezan Bank", "user_id": "demo_user"})
        await ask(graph, {"configurable": {"thread_id": "resolve-2"}},
                  {"question": "How is Engro doing?", "user_id": "demo_user"})


asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
