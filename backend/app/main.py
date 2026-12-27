from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.analysis_routes import router as analysis_router
from app.backlog_routes import router as backlog_router
from app.auth import secret
from app.logs import setup_logging
from app.chat_routes import router as chat_router
from app.records import setup_records
from app.checkpoints import setup_checkpoints
from app.db import Base, engine
from app.documents import router as documents_router
from app.documents import search_router
from app.embeddings import pull_model
from app.publish_routes import router as publish_router
from app.retrieval import prepare_database, seed_guidelines
from app.routes import router



@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    secret()  # fail at startup if it is missing
    prepare_database()
    Base.metadata.create_all(engine)
    setup_checkpoints()
    setup_records()
    if engine.dialect.name == "postgresql":
        pull_model()  # first start downloads the embedding model
        seed_guidelines()
    yield


app = FastAPI(title="Agentic PM", lifespan=lifespan)
app.include_router(router)
app.include_router(chat_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(analysis_router)
app.include_router(backlog_router)
app.include_router(publish_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
