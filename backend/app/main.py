import uuid

from fastapi import FastAPI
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
