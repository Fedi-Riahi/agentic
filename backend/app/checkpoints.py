"""Where paused workflows are saved: Postgres, or memory in tests."""
from contextlib import asynccontextmanager

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.db import engine

memory = InMemorySaver()


def postgres_url() -> str:
    return engine.url.set(drivername="postgresql").render_as_string(hide_password=False)


def setup_checkpoints() -> None:
    if engine.dialect.name == "postgresql":
        with PostgresSaver.from_conn_string(postgres_url()) as saver:
            saver.setup()


@asynccontextmanager
async def checkpointer():
    if engine.dialect.name != "postgresql":
        yield memory
        return
    async with AsyncPostgresSaver.from_conn_string(postgres_url()) as saver:
        yield saver
