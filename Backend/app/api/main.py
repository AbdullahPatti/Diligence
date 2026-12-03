import asyncio
import json
import logging
import re
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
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
from .security import limiter, tickets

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
    allow_headers=["Content-Type", "Authorization"],
)

# Who is signed in for this request (None for guests). Set from the Bearer token, read by check_user.
from contextvars import ContextVar
SIGNED_IN: ContextVar[str | None] = ContextVar("signed_in", default=None)


@app.middleware("http")
async def read_session(request, call_next):
    token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if token:
        user = await asyncio.to_thread(get_store().session_user, token)
        uid = user["id"] if user else None
    else:
        # download links carry a one-use ticket, never the session token
        uid = tickets.redeem(request.query_params["ticket"]) if "ticket" in request.query_params else None
    reset = SIGNED_IN.set(uid)
    try:
        return await call_next(request)
    finally:
        SIGNED_IN.reset(reset)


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
    """Guest ids (u_...) work as before. An account's data needs that account's session token."""
    if not USER_ID_RE.match(user_id):
        raise HTTPException(400, "Invalid user_id")
    if user_id.startswith("acct_") and SIGNED_IN.get() != user_id:
        raise HTTPException(401, "Please sign in again")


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
    from ..data.synced import NotSyncedYet
    try:
        snap = await get_provider().get_company(symbol)
    except NotSyncedYet as e:
        raise HTTPException(503, str(e), headers={"Retry-After": "900"})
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


# ---------- markets, compare, calculators ----------

_market_cache: dict = {"at": 0.0, "rows": []}


async def market_rows() -> list[dict]:
    import time
    if time.time() - _market_cache["at"] > 300:  # the screener changes during the day; 5 minutes is fresh enough
        _market_cache["rows"] = await get_provider().market()
        _market_cache["at"] = time.time()
    return _market_cache["rows"]


@app.get("/api/market")
async def market():
    return await market_rows()


def parse_symbols(symbols: str) -> list[str]:
    out = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    if not 1 <= len(out) <= 4 or not all(SYMBOL_RE.match(s) for s in out):
        raise HTTPException(400, "Give 1 to 4 tickers, like FFC,EFERT")
    return list(dict.fromkeys(out))


async def build_comparison(symbols: list[str]) -> dict:
    from ..tools.metrics import compare, compute_metrics
    provider = get_provider()
    snaps = await asyncio.gather(*(provider.get_company(s) for s in symbols), return_exceptions=True)
    companies, metrics, errors = {}, {}, {}
    for sym, snap in zip(symbols, snaps):
        if isinstance(snap, Exception):
            errors[sym] = f"Could not load {sym}"
            continue
        companies[sym] = snap.model_dump(mode="json")
        metrics[sym] = compute_metrics(snap)
    return {"companies": companies, "metrics": metrics, "comparison": compare(metrics), "errors": errors}


@app.get("/api/compare")
async def compare_route(symbols: str = Query(...), days: int = Query(365, ge=30, le=1825)):
    syms = parse_symbols(symbols)
    out = await build_comparison(syms)
    provider = get_provider()
    prices = {}
    if hasattr(provider, "get_prices"):
        series = await asyncio.gather(*(provider.get_prices(s, days) for s in out["companies"]), return_exceptions=True)
        for sym, pts in zip(out["companies"], series):
            if not isinstance(pts, Exception) and pts:
                base = pts[0].close  # rebase to 100, so different prices race on one chart
                prices[sym] = [{"date": p.date.isoformat(), "close": p.close, "index": round(p.close / base * 100, 2)} for p in pts]
    out["prices"] = prices
    return out


class CalcIn(BaseModel):
    args: dict


@app.post("/api/calc/{name}")
async def calculate(name: str, body: CalcIn):
    from ..tools.calculators import CALCULATORS
    fn = CALCULATORS.get(name)
    if not fn:
        raise HTTPException(404, "Unknown calculator")
    try:
        return fn(**body.args)
    except (TypeError, ValueError) as e:
        raise HTTPException(400, str(e))


# ---------- saved notes and exports ----------

class NoteIn(BaseModel):
    user_id: str
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)
    symbols: list[str] = Field(default_factory=list, max_length=8)


@app.post("/api/notes")
async def save_note(note: NoteIn):
    check_user(note.user_id)
    return await asyncio.to_thread(get_store().save_note, note.user_id, note.title, note.body, note.symbols)


@app.get("/api/notes")
async def list_notes(user_id: str = Query(...)):
    check_user(user_id)
    return await asyncio.to_thread(get_store().list_notes, user_id)


@app.delete("/api/notes/{note_id}")
async def delete_note(note_id: str, user_id: str = Query(...)):
    check_user(user_id)
    await asyncio.to_thread(get_store().delete_note, user_id, note_id)
    return {"ok": True}


def download(text: str, filename: str, kind: str) -> Response:
    return Response(text, media_type=f"{kind}; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/notes/{note_id}.md")
async def export_note(note_id: str, user_id: str = Query(...)):
    from ..tools.exports import note_markdown
    check_user(user_id)
    note = await asyncio.to_thread(get_store().get_note, user_id, note_id)
    if not note:
        raise HTTPException(404, "Note not found")
    slug = re.sub(r"[^a-z0-9]+", "-", note["title"].lower()).strip("-")[:40] or "note"
    return download(note_markdown(note), f"diligence-{slug}.md", "text/markdown")


@app.get("/api/export/compare.csv")
async def export_compare(symbols: str = Query(...)):
    from ..tools.exports import comparison_csv
    syms = parse_symbols(symbols)
    out = await build_comparison(syms)
    return download(comparison_csv(out["comparison"]), f"diligence-{'-'.join(syms).lower()}.csv", "text/csv")


@app.get("/api/export/watchlist.csv")
async def export_watchlist(user_id: str = Query(...)):
    from ..tools.exports import to_csv
    check_user(user_id)
    symbols = set(get_store().get_watchlist(user_id))
    rows = [r for r in await market_rows() if r["symbol"] in symbols]
    cols = ["symbol", "name", "sector", "price", "change_pct", "change_1y_pct", "pe", "dividend_yield"]
    return download(to_csv(rows, cols), "diligence-watchlist.csv", "text/csv")


@app.get("/api/export/market.csv")
async def export_market():
    from ..tools.exports import to_csv
    cols = ["symbol", "name", "sector", "price", "change_pct", "change_1y_pct", "pe", "dividend_yield", "kse100"]
    return download(to_csv(await market_rows(), cols), "diligence-psx-market.csv", "text/csv")


# ---------- accounts ----------

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[a-z]{2,24}$", re.I)


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=200)
    guest_id: str | None = None


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    guest_id: str | None = None


def signed_in_response(user: dict, guest_id: str | None) -> dict:
    store = get_store()
    if guest_id and guest_id.startswith("u_") and USER_ID_RE.match(guest_id):
        store.adopt(guest_id, user["id"])  # keep what they did before signing in
    return {"token": store.new_session(user["id"]), "user": {"id": user["id"], "name": user["name"], "email": user["email"]}}


@app.post("/api/auth/register")
async def register(body: RegisterIn):
    if not EMAIL_RE.match(body.email):
        raise HTTPException(422, "That email doesn't look right")
    user = await asyncio.to_thread(get_store().create_user, body.email, body.name, body.password)
    if not user:
        raise HTTPException(409, "An account with that email already exists. Sign in instead.")
    return await asyncio.to_thread(signed_in_response, user, body.guest_id)


def client_ip(request: Request) -> str:
    # Render and Vercel put the real address first in X-Forwarded-For
    return request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?")


def too_many(*keys: str) -> None:
    if wait := limiter.blocked(*keys):
        raise HTTPException(429, f"Too many attempts. Try again in {max(wait // 60, 1)} minute(s).", headers={"Retry-After": str(wait)})


@app.post("/api/auth/login")
async def login(body: LoginIn, request: Request):
    keys = (f"email:{body.email.lower()}", f"ip:{client_ip(request)}")
    too_many(*keys)
    user = await asyncio.to_thread(get_store().login, body.email, body.password)
    if not user:
        limiter.failed(*keys)
        raise HTTPException(401, "Wrong email or password")
    limiter.succeeded(keys[0])
    return await asyncio.to_thread(signed_in_response, user, body.guest_id)


@app.post("/api/auth/ticket")
async def download_ticket():
    """A one-use link ticket for downloads (valid one minute)."""
    uid = SIGNED_IN.get()
    if not uid:
        raise HTTPException(401, "Not signed in")
    return {"ticket": tickets.issue(uid)}


class ForgotIn(BaseModel):
    email: str = Field(max_length=254)


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Field(min_length=8, max_length=200)


log = logging.getLogger("diligence.auth")


async def send_reset_email(to: str, name: str, link: str) -> None:
    s = get_settings()
    if not s.resend_api_key:
        log.warning("No RESEND_API_KEY: password reset link for %s: %s", to, link)
        return
    import httpx
    html = (f"<p>Hi {name},</p><p>Someone asked to reset your Diligence password. If it was you, "
            f'<a href="{link}">choose a new password</a>. The link works once, for 30 minutes.</p>'
            "<p>If it wasn't you, ignore this email; your password stays the same.</p>")
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {s.resend_api_key}"},
                              json={"from": s.email_from, "to": [to], "subject": "Reset your Diligence password", "html": html})
    if r.status_code >= 300:
        log.error("Reset email failed (%s): %s", r.status_code, r.text[:200])


@app.post("/api/auth/forgot")
async def forgot(body: ForgotIn, request: Request):
    """Always says the same thing, so nobody can use it to find out which emails have accounts."""
    key = f"forgot:{client_ip(request)}"
    too_many(key)
    limiter.failed(key)  # counts every request: at most 5 reset emails per 15 minutes per address
    user = await asyncio.to_thread(get_store().user_by_email, body.email)
    if user:
        token = await asyncio.to_thread(get_store().new_reset_token, user["id"])
        await send_reset_email(user["email"], user["name"], f"{get_settings().app_url}/reset?token={token}")
    return {"ok": True, "message": "If that email has an account, a reset link is on its way."}


@app.post("/api/auth/reset")
async def reset(body: ResetIn):
    if not await asyncio.to_thread(get_store().reset_password, body.token, body.password):
        raise HTTPException(400, "That reset link has expired or was already used. Ask for a new one.")
    return {"ok": True}


@app.get("/api/auth/me")
async def me():
    uid = SIGNED_IN.get()
    if not uid:
        raise HTTPException(401, "Not signed in")
    from ..agent.memory import recall
    with get_store().engine.connect() as c:
        from ..store.db import users
        from sqlalchemy import select
        row = c.execute(select(users.c.id, users.c.name, users.c.email).where(users.c.id == uid)).mappings().first()
    return {**dict(row), "memory": recall(uid)}


@app.post("/api/auth/logout")
async def logout(request: Request):
    token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if token:
        await asyncio.to_thread(get_store().end_session, token)
    return {"ok": True}


# ---------- long-term memory ----------

@app.get("/api/memory")
async def list_memory(user_id: str = Query(...)):
    check_user(user_id)
    return await asyncio.to_thread(get_store().list_memories, user_id)


class MemoryIn(BaseModel):
    user_id: str
    fact: str = Field(min_length=2, max_length=300)


@app.post("/api/memory")
async def add_memory(body: MemoryIn):
    check_user(body.user_id)
    await asyncio.to_thread(get_store().add_memory, body.user_id, "fact", body.fact)
    return {"ok": True}


@app.delete("/api/memory")
async def forget(user_id: str = Query(...), memory_id: str | None = Query(None)):
    check_user(user_id)
    await asyncio.to_thread(get_store().delete_memory, user_id, memory_id)
    return {"ok": True}


@app.get("/api/export/chat/{thread_id}.md")
async def export_thread(thread_id: str, user_id: str = Query(...)):
    """The whole chat as a Markdown file."""
    check_user(user_id)
    check_owner(thread_id, user_id)
    state = await app.state.graph.aget_state({"configurable": {"thread_id": thread_id}})
    parts = ["# Diligence research chat", ""]
    for m in state.values.get("messages", []):
        parts += [f"## {m.content}", ""] if isinstance(m, HumanMessage) else [m.content, ""]
    return download("\n".join(parts), f"diligence-chat-{thread_id[:8]}.md", "text/markdown")


@app.delete("/api/threads/{thread_id}")
async def delete_thread(thread_id: str, user_id: str = Query(...)):
    check_user(user_id)
    check_owner(thread_id, user_id)
    from ..store.db import threads
    from sqlalchemy import delete
    with get_store().engine.begin() as c:
        c.execute(delete(threads).where(threads.c.id == thread_id))
    return {"ok": True}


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
