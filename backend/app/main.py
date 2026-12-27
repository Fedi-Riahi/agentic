import json
import logging
import uuid

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from langfuse import get_client, propagate_attributes
from langfuse.langchain import CallbackHandler
from pydantic import BaseModel, Field

from app.graph import build_graph, default_llm

app = FastAPI(title="Agentic PM")
graph = build_graph(default_llm())


class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/chat")
def chat(request: ChatRequest) -> dict:
    session_id = str(uuid.uuid4())
    with propagate_attributes(session_id=session_id, user_id="dev"):
        result = graph.invoke(
            {"prompt": request.prompt}, config={"callbacks": [CallbackHandler()]}
        )
    get_client().flush()
    return {"answer": result["answer"], "session_id": session_id}


def sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest) -> StreamingResponse:
    async def events():
        session_id = str(uuid.uuid4())
        try:
            with propagate_attributes(session_id=session_id, user_id="dev"):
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
