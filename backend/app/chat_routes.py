import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from langfuse import propagate_attributes
from langfuse.langchain import CallbackHandler
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analysis_routes import sse
from app.auth import current_user
from app.checkpoints import checkpointer
from app.db import Feedback, Project, Thread, User, get_session, new_id
from app.graph import build_graph, default_llm
from app.records import log
from app.routes import owned_project

router = APIRouter(prefix="/projects/{project_id}")


def owned_thread(
    thread_id: str,
    project: Project = Depends(owned_project),
    session: Session = Depends(get_session),
) -> Thread:
    thread = session.get(Thread, thread_id)
    if thread is None or thread.project_id != project.id:
        raise HTTPException(404, "Thread not found")
    return thread


class Message(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


@router.get("/threads/{thread_id}/messages")
async def history(thread: Thread = Depends(owned_thread)) -> list[dict]:
    async with checkpointer() as saver:
        graph = build_graph(default_llm(), saver)
        state = await graph.aget_state({"configurable": {"thread_id": thread.id}})
    return [{"role": "You" if m.type == "human" else "Assistant", "text": m.text}
            for m in state.values.get("messages", [])]


@router.post("/threads/{thread_id}/chat")
def chat(
    message: Message,
    thread: Thread = Depends(owned_thread),
    user: User = Depends(current_user),
) -> StreamingResponse:
    thread_id, project_id, user_id = thread.id, thread.project_id, user.id

    async def events():
        answer, handler = "", CallbackHandler()
        try:
            log(user_id, project_id, "user_message", {"text": message.prompt}, thread_id)
            async with checkpointer() as saver:
                graph = build_graph(default_llm(), saver)
                config = {"configurable": {"thread_id": thread_id},
                          "callbacks": [handler]}
                with propagate_attributes(session_id=thread_id, user_id=user_id):
                    async for chunk, _ in graph.astream(
                        {"messages": [("human", message.prompt)]}, config,
                        stream_mode="messages",
                    ):
                        answer += chunk.text
                        yield sse({"token": chunk.text})
            log(user_id, project_id, "agent_message", {"text": answer}, thread_id, handler.last_trace_id)
            yield sse({"done": True})
        except Exception:
            logging.exception("chat failed")
            yield sse({"error": "The model call failed"})

    return StreamingResponse(events(), media_type="text/event-stream")


class Rating(BaseModel):
    target: Literal["chat", "analysis", "backlog"]
    target_id: str = Field(max_length=100)
    rating: Literal[-1, 1]
    comment: str = Field("", max_length=1000)


@router.post("/feedback", status_code=201)
def feedback(
    body: Rating,
    project: Project = Depends(owned_project),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
) -> dict:
    session.add(Feedback(id=new_id(), user_id=user.id, project_id=project.id,
                         **body.model_dump()))
    session.commit()
    log(user.id, project.id, "feedback", body.model_dump())
    return {"ok": True}
