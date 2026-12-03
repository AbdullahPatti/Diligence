"""App tables: chats (threads) and watchlists. LangGraph keeps its own tables separately."""

from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import Boolean, Column, Date, Integer, DateTime, MetaData, String, Table, create_engine, delete, select, text, update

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


usage = Table(
    "usage", metadata,
    Column("user_id", String(64), primary_key=True),
    Column("day", Date, primary_key=True),
    Column("questions", Integer, nullable=False, default=0),
)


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

    # ----- daily limit -----

    def use_question(self, user_id: str, limit: int) -> bool:
        """Count one question for today. False if the user has already reached the limit."""
        today = now().date()
        with self.engine.begin() as c:
            row = c.execute(
                select(usage.c.questions).where(usage.c.user_id == user_id, usage.c.day == today).with_for_update()
            ).first()
            if row and row[0] >= limit:
                return False
            if row:
                c.execute(update(usage).where(usage.c.user_id == user_id, usage.c.day == today)
                          .values(questions=usage.c.questions + 1))
            else:
                c.execute(usage.insert().values(user_id=user_id, day=today, questions=1))
        return True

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
