"""Append-only interaction log, and long-term memory per user and project."""
import logging
from contextlib import contextmanager
from datetime import UTC, datetime

from langgraph.store.memory import InMemoryStore
from langgraph.store.postgres import PostgresStore
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.checkpoints import postgres_url
from app.db import Interaction, engine, new_id

logger = logging.getLogger("interactions")
_memory = InMemoryStore()


def log(user_id: str, project_id: str, kind: str, payload: dict, session_id: str = "",
        trace_id: str | None = None) -> None:
    payload = {**payload, "trace_id": trace_id}
    entry = Interaction(id=new_id(), user_id=user_id, project_id=project_id, kind=kind,
                        session_id=session_id, payload=payload,
                        created_at=datetime.now(UTC).isoformat())
    # Structured log line: identifiers only, no content.
    line = {"interaction_id": entry.id, "user_id": user_id, "project_id": project_id,
            "session_id": session_id, "trace_id": trace_id, "kind": kind}
    with Session(engine) as session, session.begin():
        session.add(entry)
    logger.info("interaction", extra={"ids": line})


@contextmanager
def store():
    if engine.dialect.name != "postgresql":
        yield _memory
        return
    with PostgresStore.from_conn_string(postgres_url()) as postgres:
        yield postgres


def setup_records() -> None:
    if engine.dialect.name != "postgresql":
        return
    with store() as s:
        s.setup()
    with engine.begin() as db:  # the database itself refuses edits to the log
        db.execute(text(
            "CREATE OR REPLACE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS "
            "$$ BEGIN RAISE EXCEPTION 'interactions is append-only'; END $$"))
        db.execute(text(
            "CREATE OR REPLACE TRIGGER append_only BEFORE UPDATE OR DELETE ON interactions "
            "FOR EACH ROW EXECUTE FUNCTION forbid_change()"))


def remember(user_id: str, project_id: str, question: str, answer: str) -> None:
    with store() as s:
        s.put((user_id, project_id), question, {"answer": answer})


def recall(user_id: str, project_id: str) -> list[str]:
    with store() as s:
        found = s.search((user_id, project_id), limit=10)
    return [f"Q: {f.key}\nA: {f.value['answer']}" for f in found]
