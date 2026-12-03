"""App tables: chats (threads) and watchlists. LangGraph keeps its own tables separately."""

from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import JSON, Boolean, Column, Date, Integer, DateTime, MetaData, String, Table, create_engine, delete, select, text, update

from ..config import get_settings

metadata = MetaData()

threads = Table(
    "threads", metadata,
    Column("id", String(64), primary_key=True),
    Column("user_id", String(64), index=True, nullable=False),
    Column("title", String(200), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

watchlist = Table(
    "watchlist", metadata,
    Column("user_id", String(64), primary_key=True),
    Column("symbol", String(16), primary_key=True),  # two-column key: one row per user per stock
    Column("added_at", DateTime(timezone=True), nullable=False),
)


alerts = Table(
    "alerts", metadata,
    Column("id", String(120), primary_key=True),  # user:symbol:kind:day, so the same alert is never stored twice
    Column("user_id", String(64), index=True, nullable=False),
    Column("symbol", String(16), nullable=False),
    Column("kind", String(20), nullable=False),     # move | results | dividend
    Column("message", String(300), nullable=False),
    Column("url", String(300)),
    Column("seen", Boolean, nullable=False, default=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


notes = Table(
    "notes", metadata,
    Column("id", String(32), primary_key=True),
    Column("user_id", String(64), index=True, nullable=False),
    Column("title", String(200), nullable=False),
    Column("body", String(20000), nullable=False),
    Column("symbols", String(200), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

usage = Table(
    "usage", metadata,
    Column("user_id", String(64), primary_key=True),
    Column("day", Date, primary_key=True),
    Column("questions", Integer, nullable=False, default=0),
)


users = Table(
    "users", metadata,
    Column("id", String(64), primary_key=True),          # acct_<hex>: same column size as guest ids
    Column("email", String(254), unique=True, nullable=False),
    Column("name", String(80), nullable=False),
    Column("password_hash", String(300), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

sessions = Table(
    "sessions", metadata,
    Column("token_hash", String(64), primary_key=True),  # sha256 of the token: a DB leak doesn't leak logins
    Column("user_id", String(64), index=True, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

memories = Table(
    "memories", metadata,
    Column("id", String(32), primary_key=True),
    Column("user_id", String(64), index=True, nullable=False),
    Column("kind", String(20), nullable=False),           # name | interest | fact
    Column("fact", String(300), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

reset_tokens = Table(
    "reset_tokens", metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("user_id", String(64), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)

snapshots = Table(
    "snapshots", metadata,
    Column("key", String(80), primary_key=True),   # market | companies | company:FFC | prices:FFC
    Column("data", JSON, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

sync_wants = Table(
    "sync_wants", metadata,
    Column("symbol", String(16), primary_key=True),  # asked for, not synced yet: the next sync fetches it
    Column("requested_at", DateTime(timezone=True), nullable=False),
)

SESSION_DAYS = 30
RESET_MINUTES = 30


def hash_password(password: str, salt: bytes | None = None) -> str:
    import hashlib, os
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    import hmac
    _, salt, _digest = stored.split("$")
    return hmac.compare_digest(hash_password(password, bytes.fromhex(salt)), stored)


def _token_hash(token: str) -> str:
    import hashlib
    return hashlib.sha256(token.encode()).hexdigest()


def now() -> datetime:
    return datetime.now(timezone.utc)


class Store:
    def __init__(self, url: str):
        # SQLAlchemy needs to know which driver to use: psycopg
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
        self.engine = create_engine(url, pool_pre_ping=True)
        metadata.create_all(self.engine)  # creates the tables if they don't exist

    def ping(self) -> None:
        with self.engine.connect() as c:
            c.execute(text("SELECT 1"))

    # ----- chats -----

    def save_thread(self, thread_id: str, user_id: str, title: str) -> None:
        with self.engine.begin() as c:  # begin() = commit automatically at the end
            exists = c.execute(select(threads.c.id).where(threads.c.id == thread_id)).first()
            if exists:
                c.execute(update(threads).where(threads.c.id == thread_id).values(updated_at=now()))
            else:
                c.execute(threads.insert().values(
                    id=thread_id, user_id=user_id, title=title[:200], created_at=now(), updated_at=now()
                ))

    def list_threads(self, user_id: str) -> list[dict]:
        with self.engine.connect() as c:
            rows = c.execute(
                select(threads).where(threads.c.user_id == user_id).order_by(threads.c.updated_at.desc()).limit(50)
            ).mappings()
            return [dict(r) for r in rows]

    def thread_owner(self, thread_id: str) -> str | None:
        with self.engine.connect() as c:
            row = c.execute(select(threads.c.user_id).where(threads.c.id == thread_id)).first()
            return row[0] if row else None

    # ----- watchlist -----

    def get_watchlist(self, user_id: str) -> list[str]:
        with self.engine.connect() as c:
            rows = c.execute(
                select(watchlist.c.symbol).where(watchlist.c.user_id == user_id).order_by(watchlist.c.added_at)
            )
            return [r[0] for r in rows]

    def add_to_watchlist(self, user_id: str, symbols: list[str]) -> list[str]:
        """Add only the stocks not already there. Returns what was actually added."""
        current = set(self.get_watchlist(user_id))
        new = [s for s in symbols if s not in current]
        if new:
            with self.engine.begin() as c:
                c.execute(watchlist.insert(), [{"user_id": user_id, "symbol": s, "added_at": now()} for s in new])
        return new

    def remove_from_watchlist(self, user_id: str, symbol: str) -> None:
        with self.engine.begin() as c:
            c.execute(delete(watchlist).where(watchlist.c.user_id == user_id, watchlist.c.symbol == symbol))


    def watchers(self) -> dict[str, list[str]]:
        """symbol -> users watching it"""
        out: dict[str, list[str]] = {}
        with self.engine.connect() as c:
            for user_id, symbol in c.execute(select(watchlist.c.user_id, watchlist.c.symbol)):
                out.setdefault(symbol, []).append(user_id)
        return out

    # ----- saved notes (records) -----

    def save_note(self, user_id: str, title: str, body: str, symbols: list[str]) -> dict:
        import uuid
        row = {"id": uuid.uuid4().hex, "user_id": user_id, "title": title[:200], "body": body[:20000],
               "symbols": ",".join(symbols)[:200], "created_at": now()}
        with self.engine.begin() as c:
            c.execute(notes.insert().values(**row))
        return row

    def list_notes(self, user_id: str) -> list[dict]:
        with self.engine.connect() as c:
            rows = c.execute(select(notes).where(notes.c.user_id == user_id).order_by(notes.c.created_at.desc()).limit(100))
            return [dict(r) for r in rows.mappings()]

    def get_note(self, user_id: str, note_id: str) -> dict | None:
        with self.engine.connect() as c:
            row = c.execute(select(notes).where(notes.c.id == note_id, notes.c.user_id == user_id)).mappings().first()
            return dict(row) if row else None

    def delete_note(self, user_id: str, note_id: str) -> None:
        with self.engine.begin() as c:
            c.execute(delete(notes).where(notes.c.id == note_id, notes.c.user_id == user_id))

    # ----- daily limit -----

    def use_question(self, user_id: str, limit: int) -> bool:
        """Count one question for today. False if the user has already reached the limit.

        One atomic upsert, so two questions sent at the same moment can't both create today's row."""
        from sqlalchemy.dialects.postgresql import insert
        today = now().date()
        stmt = insert(usage).values(user_id=user_id, day=today, questions=1)
        stmt = stmt.on_conflict_do_update(
            index_elements=[usage.c.user_id, usage.c.day],
            set_={"questions": usage.c.questions + 1},
            where=usage.c.questions < limit,
        ).returning(usage.c.questions)
        with self.engine.begin() as c:
            return c.execute(stmt).first() is not None  # no row back = the limit was already reached

    # ----- PSX snapshots (DATA_MODE=synced) -----

    def put_snapshot(self, key: str, data) -> None:
        from sqlalchemy.dialects.postgresql import insert
        stmt = insert(snapshots).values(key=key, data=data, updated_at=now())
        with self.engine.begin() as c:
            c.execute(stmt.on_conflict_do_update(index_elements=[snapshots.c.key], set_={"data": data, "updated_at": now()}))

    def get_snapshot(self, key: str):
        with self.engine.connect() as c:
            row = c.execute(select(snapshots.c.data).where(snapshots.c.key == key)).first()
            return row[0] if row else None

    def snapshot_times(self, prefix: str) -> dict[str, datetime]:
        with self.engine.connect() as c:
            rows = c.execute(select(snapshots.c.key, snapshots.c.updated_at).where(snapshots.c.key.startswith(prefix)))
            return {k.removeprefix(prefix): t for k, t in rows}

    def want(self, symbol: str) -> None:
        from sqlalchemy.dialects.postgresql import insert
        with self.engine.begin() as c:
            c.execute(insert(sync_wants).values(symbol=symbol, requested_at=now()).on_conflict_do_nothing())

    def wanted(self) -> list[str]:
        with self.engine.connect() as c:
            return [r[0] for r in c.execute(select(sync_wants.c.symbol))]

    def unwant(self, symbol: str) -> None:
        with self.engine.begin() as c:
            c.execute(delete(sync_wants).where(sync_wants.c.symbol == symbol))

    # ----- accounts -----

    def create_user(self, email: str, name: str, password: str) -> dict | None:
        """None if the email is taken."""
        import uuid
        row = {"id": "acct_" + uuid.uuid4().hex[:24], "email": email.lower(), "name": name.strip()[:80],
               "password_hash": hash_password(password), "created_at": now()}
        with self.engine.begin() as c:
            if c.execute(select(users.c.id).where(users.c.email == row["email"])).first():
                return None
            c.execute(users.insert().values(**row))
        if row["name"]:
            self.add_memory(row["id"], "name", row["name"])
        return row

    def login(self, email: str, password: str) -> dict | None:
        with self.engine.connect() as c:
            row = c.execute(select(users).where(users.c.email == email.lower())).mappings().first()
        if not row or not check_password(password, row["password_hash"]):
            return None
        return dict(row)

    def new_session(self, user_id: str) -> str:
        import secrets
        token = secrets.token_urlsafe(32)
        with self.engine.begin() as c:
            c.execute(sessions.insert().values(token_hash=_token_hash(token), user_id=user_id, created_at=now()))
        return token

    def session_user(self, token: str) -> dict | None:
        from datetime import timedelta
        with self.engine.connect() as c:
            row = c.execute(
                select(users.c.id, users.c.email, users.c.name)
                .join(sessions, sessions.c.user_id == users.c.id)
                .where(sessions.c.token_hash == _token_hash(token), sessions.c.created_at > now() - timedelta(days=SESSION_DAYS))
            ).mappings().first()
            return dict(row) if row else None

    def end_session(self, token: str) -> None:
        with self.engine.begin() as c:
            c.execute(delete(sessions).where(sessions.c.token_hash == _token_hash(token)))

    def user_by_email(self, email: str) -> dict | None:
        with self.engine.connect() as c:
            row = c.execute(select(users.c.id, users.c.name, users.c.email).where(users.c.email == email.lower())).mappings().first()
            return dict(row) if row else None

    def new_reset_token(self, user_id: str) -> str:
        import secrets
        from datetime import timedelta
        token = secrets.token_urlsafe(32)
        with self.engine.begin() as c:
            c.execute(delete(reset_tokens).where(reset_tokens.c.user_id == user_id))  # only the newest link works
            c.execute(reset_tokens.insert().values(token_hash=_token_hash(token), user_id=user_id,
                                                   expires_at=now() + timedelta(minutes=RESET_MINUTES)))
        return token

    def reset_password(self, token: str, password: str) -> bool:
        """Use a reset link once. Signs the user out everywhere."""
        with self.engine.begin() as c:
            row = c.execute(select(reset_tokens).where(reset_tokens.c.token_hash == _token_hash(token))).mappings().first()
            if not row or row["expires_at"] < now():
                return False
            c.execute(update(users).where(users.c.id == row["user_id"]).values(password_hash=hash_password(password)))
            c.execute(delete(reset_tokens).where(reset_tokens.c.user_id == row["user_id"]))
            c.execute(delete(sessions).where(sessions.c.user_id == row["user_id"]))
        return True

    def adopt(self, guest_id: str, user_id: str) -> None:
        """Move a guest's chats, notes, alerts and watchlist into their new account."""
        with self.engine.begin() as c:
            for t in (threads, notes, alerts):
                c.execute(update(t).where(t.c.user_id == guest_id).values(user_id=user_id))
            mine = {r[0] for r in c.execute(select(watchlist.c.symbol).where(watchlist.c.user_id == user_id))}
            for (sym,) in c.execute(select(watchlist.c.symbol).where(watchlist.c.user_id == guest_id)).all():
                if sym not in mine:
                    c.execute(watchlist.insert().values(user_id=user_id, symbol=sym, added_at=now()))
            c.execute(delete(watchlist).where(watchlist.c.user_id == guest_id))

    # ----- long-term memory -----

    def add_memory(self, user_id: str, kind: str, fact: str) -> None:
        """Remember one fact. A new name replaces the old one; repeats are ignored."""
        import uuid
        fact = fact.strip()[:300]
        with self.engine.begin() as c:
            if kind == "name":
                c.execute(delete(memories).where(memories.c.user_id == user_id, memories.c.kind == "name"))
            elif c.execute(select(memories.c.id).where(memories.c.user_id == user_id, memories.c.fact.ilike(fact))).first():
                return
            c.execute(memories.insert().values(id=uuid.uuid4().hex, user_id=user_id, kind=kind, fact=fact, created_at=now()))

    def list_memories(self, user_id: str) -> list[dict]:
        with self.engine.connect() as c:
            rows = c.execute(select(memories).where(memories.c.user_id == user_id).order_by(memories.c.created_at)).mappings()
            return [dict(r) for r in rows]

    def delete_memory(self, user_id: str, memory_id: str | None = None) -> None:
        """Forget one fact, or everything if no id is given."""
        q = delete(memories).where(memories.c.user_id == user_id)
        if memory_id:
            q = q.where(memories.c.id == memory_id)
        with self.engine.begin() as c:
            c.execute(q)

    # ----- alerts -----

    def add_alert(self, user_id: str, symbol: str, kind: str, day: str, message: str, url: str | None = None) -> bool:
        """Store an alert once. Returns False if it already existed."""
        alert_id = f"{user_id}:{symbol}:{kind}:{day}"
        with self.engine.begin() as c:
            if c.execute(select(alerts.c.id).where(alerts.c.id == alert_id)).first():
                return False
            c.execute(alerts.insert().values(id=alert_id, user_id=user_id, symbol=symbol, kind=kind,
                                             message=message[:300], url=url, seen=False, created_at=now()))
        return True

    def list_alerts(self, user_id: str) -> list[dict]:
        with self.engine.connect() as c:
            rows = c.execute(
                select(alerts).where(alerts.c.user_id == user_id).order_by(alerts.c.created_at.desc()).limit(30)
            ).mappings()
            return [dict(r) for r in rows]

    def mark_alerts_seen(self, user_id: str) -> None:
        with self.engine.begin() as c:
            c.execute(update(alerts).where(alerts.c.user_id == user_id).values(seen=True))


@lru_cache
def get_store() -> Store:
    return Store(get_settings().database_url)
