import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langgraph.types import Command

from app.agent.checkpoint import open_checkpointer
from app.agent.graph import build
from app.config import get_settings
from app.store.db import get_store

get_settings()


async def main():
    async with open_checkpointer() as saver:
        graph = build(saver)
        config = {"configurable": {"thread_id": "demo-chat-1"}}  # like a chat id

        # What's saved from earlier runs? (empty the first time)
        print("Watchlist saved from before:", get_store().get_watchlist("demo_user"))

        # 1. Ask. The graph pauses at confirm.
        result = await graph.ainvoke({"question": "add FFC and EFERT to my watchlist", "user_id": "demo_user"}, config)
        print("\nAgent is waiting:", result["__interrupt__"][0].value["message"])

        # 2. The human decides
        choice = input("Type yes or no: ").strip().lower()
        decision = "approve" if choice == "yes" else "reject"

        # 3. Resume from where it paused
        result = await graph.ainvoke(Command(resume=decision), config)
        print("\nAgent:", result["answer"])


asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
