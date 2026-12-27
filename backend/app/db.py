import os
import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

# Not DATABASE_URL: in .env that name belongs to Langfuse's database.
URL = os.getenv("APP_DB_URL") or (
    f"postgresql+psycopg://app:{os.getenv('APP_DB_PASSWORD', '')}@app-db:5432/app"
)
engine = create_engine(URL, pool_pre_ping=True)


def new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str]


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))


class Thread(Base):
    __tablename__ = "threads"
    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(120))


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))


class Chunk(Base):
    __tablename__ = "document_chunks"
    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    position: Mapped[int]
    section: Mapped[str] = mapped_column(String(500))
    text: Mapped[str] = mapped_column(Text)


VECTOR = Vector(768).with_variant(JSON(), "sqlite")


class ChunkEmbedding(Base):
    __tablename__ = "chunk_embeddings"
    chunk_id: Mapped[str] = mapped_column(ForeignKey("document_chunks.id"), primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(VECTOR)


class Guideline(Base):
    __tablename__ = "guidelines"
    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    source: Mapped[str]
    title: Mapped[str]
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(VECTOR)


class AnalysisRecord(Base):
    __tablename__ = "analyses"
    id: Mapped[str] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    result: Mapped[dict] = mapped_column(JSON)


class Backlog(Base):
    __tablename__ = "backlogs"
    __table_args__ = (UniqueConstraint("document_id", "version"),)
    id: Mapped[str] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    version: Mapped[int]
    content: Mapped[dict] = mapped_column(JSON)


class Publication(Base):
    __tablename__ = "publications"
    id: Mapped[str] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    status: Mapped[str]
    results: Mapped[list] = mapped_column(JSON)


class Interaction(Base):
    __tablename__ = "interactions"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(index=True)
    project_id: Mapped[str] = mapped_column(index=True)
    session_id: Mapped[str]
    kind: Mapped[str]
    created_at: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)


class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    project_id: Mapped[str]
    target: Mapped[str]
    target_id: Mapped[str]
    rating: Mapped[int]
    comment: Mapped[str] = mapped_column(Text)


def get_session():
    with Session(engine) as session:
        yield session
