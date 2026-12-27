import json
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from langfuse import get_client, propagate_attributes
from langfuse.langchain import CallbackHandler
from pydantic import BaseModel, Field

from app.analysis_routes import router as analysis_router
from app.backlog_routes import router as backlog_router
from app.checkpoints import setup_checkpoints
from app.auth import current_user, secret
from app.db import Base, User, engine
from app.documents import router as documents_router
from app.documents import search_router
from app.embeddings import pull_model
from app.graph import build_graph, default_llm
from app.publish_routes import router as publish_router
from app.retrieval import prepare_database, seed_guidelines
from app.routes import router



@asynccontextmanager
async def lifespan(_: FastAPI):
    secret()  # fail at startup if it is missing
    prepare_database()
    Base.metadata.create_all(engine)
    setup_checkpoints()
    if engine.dialect.name == "postgresql":
        pull_model()  # first start downloads the embedding model
        seed_guidelines()
    yield


app = FastAPI(title="Agentic PM", lifespan=lifespan)
app.include_router(router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(analysis_router)
app.include_router(backlog_router)
app.include_router(publish_router)
graph = build_graph(default_llm())


class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/chat")
def chat(request: ChatRequest, user: User = Depends(current_user)) -> dict:
    session_id = str(uuid.uuid4())
    with propagate_attributes(session_id=session_id, user_id=user.id):
        result = graph.invoke(
            {"prompt": request.prompt}, config={"callbacks": [CallbackHandler()]}
        )
    get_client().flush()
    return {"answer": result["answer"], "session_id": session_id}


def sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


@app.post("/chat/stream")
async def chat_stream(
    request: ChatRequest, user: User = Depends(current_user)
) -> StreamingResponse:
    user_id = user.id
    async def events():
        session_id = str(uuid.uuid4())
        try:
            with propagate_attributes(session_id=session_id, user_id=user_id):
                async for chunk, _ in graph.astream(
                    {"prompt": request.prompt},
                    config={"callbacks": [CallbackHandler()]},
                    stream_mode="messages",
                ):
                    if chunk.text:
                        yield sse({"token": chunk.text})
            yield sse({"done": True, "session_id": session_id})
        except Exception:
            logging.exception("chat stream failed")
            yield sse({"error": "The model call failed"})

    return StreamingResponse(events(), media_type="text/event-stream")
