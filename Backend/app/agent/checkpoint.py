from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from ..config import get_settings


@asynccontextmanager
async def open_checkpointer():
    """Open a connection to Postgres that LangGraph uses to save progress."""
    async with AsyncPostgresSaver.from_conn_string(get_settings().database_url) as saver:
        await saver.setup()  # creates LangGraph's tables the first time; safe to run every time
        yield saver
