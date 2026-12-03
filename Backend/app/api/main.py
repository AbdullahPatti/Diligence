import json
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from langgraph.types import Command
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from ..agent.checkpoint import open_checkpointer
from ..agent.graph import build
from ..config import get_settings

logger = logging.getLogger("diligence")


# Runs once when the server starts, and cleans up when it stops
@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings()  # loads .env (LangSmith)
    async with open_checkpointer() as saver:
        app.state.graph = build(saver)  # one graph, shared by all requests
        yield


app = FastAPI(title="Diligence API", lifespan=lifespan)


# ---------- request bodies ----------

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = None  # empty = start a new chat


class ResumeIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")


# ---------- helpers ----------

def event(kind: str, data: dict) -> dict:
    return {"event": kind, "data": json.dumps(data, default=str)}


def config_for(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "metadata": {"thread_id": thread_id}}


async def pending_approval(thread_id: str) -> dict | None:
    """Is this chat paused, waiting for a yes or no?"""
    state = await app.state.graph.aget_state(config_for(thread_id))
    for task in state.tasks:
        for intr in task.interrupts:
            return intr.value
    return None


async def run(inp, thread_id: str):
    """Run the graph and turn its events into SSE messages."""
    yield event("thread", {"thread_id": thread_id})
    try:
        async for mode, chunk in app.state.graph.astream(
            inp, config_for(thread_id), stream_mode=["custom", "updates"]
        ):
            if mode == "custom":
                yield event(chunk.pop("type"), chunk)  # e.g. "step"
            elif "__interrupt__" in chunk:
                yield event("approval", chunk["__interrupt__"][0].value)
            else:
                for node, update in chunk.items():
                    if isinstance(update, dict) and update.get("answer"):
                        yield event("answer", {"text": update["answer"]})
    except Exception:
        logger.exception("run failed")
        yield event("error", {"message": "Something went wrong. Please try again."})
    yield event("done", {})


# ---------- routes ----------

@app.post("/api/chat")
async def chat(body: ChatIn):
    thread_id = body.thread_id or uuid.uuid4().hex
    if body.thread_id and await pending_approval(thread_id):
        raise HTTPException(409, "Answer the pending approval first")
    return EventSourceResponse(run({"question": body.message}, thread_id))


@app.post("/api/chat/{thread_id}/resume")
async def resume(thread_id: str, body: ResumeIn):
    if not await pending_approval(thread_id):
        raise HTTPException(409, "Nothing is waiting for approval")
    return EventSourceResponse(run(Command(resume=body.decision), thread_id))


@app.get("/health")
async def health():
    return {"ok": True}
