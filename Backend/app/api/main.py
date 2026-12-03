import asyncio
import json
import logging
import re
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain_core.messages import HumanMessage
from langgraph.types import Command
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from ..agent.checkpoint import open_checkpointer
from ..agent.graph import build
from ..config import get_settings
from ..data.provider import get_provider
from ..jobs.refresh import daily_loop
from ..store.db import get_store

logger = logging.getLogger("diligence")


# Runs once when the server starts, and cleans up when it stops
@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings()  # loads .env (LangSmith)
    async with open_checkpointer() as saver:
        app.state.graph = build(saver)  # one graph, shared by all requests
        job = asyncio.create_task(daily_loop())  # refresh + alerts every weekday after market close
        yield
        job.cancel()


app = FastAPI(title="Diligence API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().frontend_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


# ---------- request bodies ----------

class ChatIn(BaseModel):
    user_id: str
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = None  # empty = start a new chat


class ResumeIn(BaseModel):
    user_id: str
    decision: str | None = Field(default=None, pattern="^(approve|reject)$")
    choice: str | None = Field(default=None, pattern="^[A-Z0-9]{1,12}$")


# ---------- helpers ----------

def event(kind: str, data: dict) -> dict:
    return {"event": kind, "data": json.dumps(data, default=str)}


USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")


def check_user(user_id: str) -> None:
    if not USER_ID_RE.match(user_id):
        raise HTTPException(400, "Invalid user_id")


def check_owner(thread_id: str, user_id: str) -> None:
    owner = get_store().thread_owner(thread_id)
    if owner is None:
        raise HTTPException(404, "Chat not found")
    if owner != user_id:
        raise HTTPException(403, "Not your chat")


def config_for(thread_id: str, user_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "metadata": {"thread_id": thread_id, "user_id": user_id}}


async def pending_approval(thread_id: str) -> dict | None:
    """Is this chat paused, waiting for a yes or no?"""
    state = await app.state.graph.aget_state({"configurable": {"thread_id": thread_id}})
    for task in state.tasks:
        for intr in task.interrupts:
            return intr.value
    return None


async def run(inp, thread_id: str, user_id: str):
    """Run the graph and turn its events into SSE messages."""
    yield event("thread", {"thread_id": thread_id})
    try:
        async for mode, chunk in app.state.graph.astream(
            inp, config_for(thread_id, user_id), stream_mode=["custom", "updates", "messages"]
        ):
            if mode == "custom":
                yield event(chunk.pop("type"), chunk)  # e.g. "step"
            elif mode == "messages":
                msg, meta = chunk
                if meta.get("langgraph_node") == "write_report" and msg.text:
                    yield event("token", {"text": msg.text})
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
    check_user(body.user_id)
    thread_id = body.thread_id or uuid.uuid4().hex
    if body.thread_id:
        check_owner(thread_id, body.user_id)
        if await pending_approval(thread_id):
            raise HTTPException(409, "Answer the pending approval first")
    limit = get_settings().daily_question_limit
    if not await asyncio.to_thread(get_store().use_question, body.user_id, limit):
        raise HTTPException(429, f"You've asked {limit} questions today, the daily limit. It resets at midnight UTC.")
    get_store().save_thread(thread_id, body.user_id, body.message)  # first message becomes the title
    inp = {"question": body.message, "user_id": body.user_id}
    return EventSourceResponse(run(inp, thread_id, body.user_id))


@app.post("/api/chat/{thread_id}/resume")
async def resume(thread_id: str, body: ResumeIn):
    check_user(body.user_id)
    check_owner(thread_id, body.user_id)
    if not await pending_approval(thread_id):
        raise HTTPException(409, "Nothing is waiting for approval")
    if not body.decision and not body.choice:
        raise HTTPException(422, "Send a decision or a choice")
    value = body.choice or body.decision
    return EventSourceResponse(run(Command(resume=value), thread_id, body.user_id))


@app.get("/api/threads")
async def list_threads(user_id: str = Query(...)):
    check_user(user_id)
    return await asyncio.to_thread(get_store().list_threads, user_id)


@app.get("/api/threads/{thread_id}")
async def get_thread(thread_id: str, user_id: str = Query(...)):
    check_user(user_id)
    check_owner(thread_id, user_id)
    state = await app.state.graph.aget_state({"configurable": {"thread_id": thread_id}})
    messages = []
    for m in state.values.get("messages", []):
        role = "user" if isinstance(m, HumanMessage) else "assistant"
        messages.append({"role": role, "content": m.content})
    return {"thread_id": thread_id, "messages": messages, "pending_approval": await pending_approval(thread_id)}


@app.get("/api/watchlist")
async def get_watchlist(user_id: str = Query(...)):
    check_user(user_id)
    return {"symbols": get_store().get_watchlist(user_id)}


@app.post("/api/watchlist/{symbol}")
async def add_to_watchlist(symbol: str, user_id: str = Query(...)):
    """The user pressed "Watch" themselves, so no approval step is needed."""
    check_user(user_id)
    symbol = symbol.upper()
    if symbol not in await get_provider().companies():
        raise HTTPException(404, "Unknown symbol")
    get_store().add_to_watchlist(user_id, [symbol])
    return {"symbols": get_store().get_watchlist(user_id)}


@app.delete("/api/watchlist/{symbol}")
async def remove_from_watchlist(symbol: str, user_id: str = Query(...)):
    check_user(user_id)
    get_store().remove_from_watchlist(user_id, symbol.upper())
    return {"symbols": get_store().get_watchlist(user_id)}


# ---------- companies ----------

SYMBOL_RE = re.compile(r"^[A-Z0-9]{1,12}$")


@app.get("/api/companies/search")
async def search(q: str = Query(..., min_length=1, max_length=60)):
    from ..tools.search import search_companies
    return search_companies(q, await get_provider().companies(), limit=8)


@app.get("/api/companies/{symbol}")
async def company(symbol: str):
    symbol = symbol.upper()
    if not SYMBOL_RE.match(symbol):
        raise HTTPException(400, "Invalid symbol")
    try:
        snap = await get_provider().get_company(symbol)
    except Exception:
        raise HTTPException(404, f"Could not load {symbol}")
    return snap.model_dump(mode="json")


@app.get("/api/companies/{symbol}/prices")
async def prices(symbol: str, days: int = Query(365, ge=7, le=1825)):
    symbol = symbol.upper()
    if not SYMBOL_RE.match(symbol):
        raise HTTPException(400, "Invalid symbol")
    provider = get_provider()
    if not hasattr(provider, "get_prices"):
        return []  # fixture mode has no price history
    return [p.model_dump(mode="json") for p in await provider.get_prices(symbol, days)]


# ---------- alerts ----------

@app.get("/api/alerts")
async def list_alerts(user_id: str = Query(...)):
    check_user(user_id)
    return await asyncio.to_thread(get_store().list_alerts, user_id)


@app.post("/api/alerts/seen")
async def alerts_seen(user_id: str = Query(...)):
    check_user(user_id)
    await asyncio.to_thread(get_store().mark_alerts_seen, user_id)
    return {"ok": True}


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/health/db")
async def health_db():
    """For the uptime monitor. Same lesson as TaxChronos: keeps the database awake."""
    try:
        await asyncio.wait_for(asyncio.to_thread(get_store().ping), timeout=3)
        return {"ok": True, "database": "ok"}
    except Exception:
        return JSONResponse(status_code=503, content={"ok": False, "database": "unreachable"})
