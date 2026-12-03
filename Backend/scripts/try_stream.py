import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.checkpoint import open_checkpointer
from app.agent.graph import build
from app.config import get_settings

get_settings()


async def ask(graph, config, question):
    print(f"\nYOU: {question}")
    # stream instead of ainvoke: we get events WHILE the graph runs
    async for mode, chunk in graph.astream({"question": question}, config, stream_mode=["custom", "updates"]):
        if mode == "custom" and chunk["type"] == "step":
            icon = {"running": "...", "done": "OK ", "error": "X  "}[chunk["status"]]
            print(f"   {icon} {chunk['label']}")
        elif mode == "updates":
            for node, update in chunk.items():
                if isinstance(update, dict) and "answer" in update:
                    print("AGENT:\n   " + update["answer"].replace("\n", "\n   "))


async def main():
    async with open_checkpointer() as saver:
        graph = build(saver)
        config = {"configurable": {"thread_id": "stream-test-1"}}
        await ask(graph, config, "Compare FFC and EFERT")
        await ask(graph, config, "Tell me about FFC")  # same chat: should show ONLY FFC


asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
