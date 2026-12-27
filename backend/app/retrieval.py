import math
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import embeddings
from app.db import Chunk, ChunkEmbedding, Document, Guideline, engine

KNOWLEDGE = Path(__file__).parent / "knowledge" / "scrum-guidelines.md"


def prepare_database() -> None:
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))


def seed_guidelines() -> None:
    """Replace the guideline index with the current file."""
    blocks = [b.strip().split("\n", 1) for b in KNOWLEDGE.read_text("utf-8").split("## ")]
    blocks = [b for b in blocks if len(b) == 2]
    vectors = embeddings.embed([f"{title}\n{body}" for title, body in blocks])
    with Session(engine) as session, session.begin():
        session.query(Guideline).delete()
        session.add_all(
            Guideline(source=KNOWLEDGE.name, title=title, text=body, embedding=vector)
            for (title, body), vector in zip(blocks, vectors, strict=True)
        )


def cosine_distance(a: list[float], b: list[float]) -> float:
    norm = math.hypot(*a) * math.hypot(*b)
    return 1 - sum(x * y for x, y in zip(a, b)) / norm if norm else 1.0


def nearest(session: Session, statement, column, vector: list[float], limit: int) -> list:
    if engine.dialect.name == "postgresql":
        ordered = statement.order_by(column.cosine_distance(vector)).limit(limit)
        return list(session.execute(ordered))
    # SQLite is only used by the tests.
    rows = list(session.execute(statement))
    rows.sort(key=lambda r: cosine_distance(r[-1], vector))
    return rows[:limit]


def search(session: Session, project_id: str, query: str, limit: int = 4) -> dict:
    [vector] = embeddings.embed([query], "query")
    spec = (
        select(Document.name, Chunk.section, Chunk.text, ChunkEmbedding.embedding)
        .join(Chunk, Chunk.document_id == Document.id)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == Chunk.id)
        .where(Document.project_id == project_id)
    )
    guides = select(Guideline.source, Guideline.title, Guideline.text, Guideline.embedding)
    return {
        key: [
            {"source": r[0], "title": r[1], "text": r[2]}
            for r in nearest(session, statement, column, vector, limit)
        ]
        for key, statement, column in (
            ("specification", spec, ChunkEmbedding.embedding),
            ("guidelines", guides, Guideline.embedding),
        )
    }


def guidelines(session: Session, query: str, limit: int = 3) -> list:
    [vector] = embeddings.embed([query], "query")
    statement = select(Guideline.title, Guideline.text, Guideline.embedding)
    return nearest(session, statement, Guideline.embedding, vector, limit)
