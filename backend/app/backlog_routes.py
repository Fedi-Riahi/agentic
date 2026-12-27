import logging
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from langfuse import propagate_attributes
from langfuse.langchain import CallbackHandler
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import retrieval
from app.analysis_routes import owned_document, sse
from app.auth import current_user
from app.backlog import MAX_REQUIREMENTS, build_backlog_graph, requirements
from app.learning import lessons
from app.records import log
from app.db import AnalysisRecord, Backlog, Document, User, engine, get_session, new_id

router = APIRouter(prefix="/projects/{project_id}/documents/{document_id}")
STORY = re.compile(r"^As an? .+, I want .+ so that .+", re.S)
CRITERION = re.compile(r"^Given .+When .+Then .+", re.S)


def latest(session: Session, document_id: str) -> Backlog | None:
    return session.scalar(
        select(Backlog).where(Backlog.document_id == document_id)
        .order_by(Backlog.version.desc()).limit(1)
    )


def view(backlog: Backlog | None) -> dict:
    if backlog is None:
        return {}
    return {"version": backlog.version, **backlog.content}


def add_version(session: Session, document_id: str, content: dict) -> Backlog:
    previous = latest(session, document_id)
    backlog = Backlog(
        id=new_id(), document_id=document_id, content=content,
        version=previous.version + 1 if previous else 1,
    )
    session.add(backlog)
    session.commit()
    return backlog


@router.get("/backlog")
def get_backlog(
    document: Document = Depends(owned_document), session: Session = Depends(get_session)
) -> dict:
    return view(latest(session, document.id))


@router.post("/backlog")
def generate(
    document: Document = Depends(owned_document),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
) -> StreamingResponse:
    records = session.scalars(
        select(AnalysisRecord).where(AnalysisRecord.document_id == document.id)
    ).all()
    # Records have no timestamp yet, so prefer one that includes client answers.
    done = [r.result["result"] for r in records if not r.result.get("pending")]
    if not done:
        raise HTTPException(409, "Analyse the document and answer the questions first")
    answered = [r for r in done if "Clarification answer" in str(r)]
    source = (answered or done)[-1]
    total = len(requirements({"analysis": source}))
    if not 0 < total <= MAX_REQUIREMENTS:
        raise HTTPException(422, f"Need 1 to {MAX_REQUIREMENTS} requirements, found {total}")
    guides = retrieval.guidelines(session, "user story acceptance criteria epics enablers", 4)
    state = {"analysis": source, "guidelines": "\n".join(g.text for g in guides)}
    learned = lessons(session, user.id)
    if learned:
        state["guidelines"] += ("\n\nFollow this reviewer's style. Do not copy facts "
                                "from these examples:\n" + "\n".join(learned))
    document_id, user_id, titles = document.id, user.id, [g.title for g in guides]
    project_id = document.project_id

    async def events():
        try:
            yield sse({"stage": "Grouping requirements into epics"})
            items, count = [], 0
            handler, run_id = CallbackHandler(), new_id()
            with propagate_attributes(session_id=run_id, user_id=user_id):
                async for update in build_backlog_graph().astream(
                    state,
                    config={"callbacks": [handler], "recursion_limit": 50},
                    stream_mode="updates",
                ):
                    node, change = next(iter(update.items()))
                    items = change["items"]
                    count += node == "story"
                    yield sse({"stage": f"Stories written: {count} of {total}"})
            with Session(engine) as db:
                content = {"items": items, "guidelines_used": titles,
                           "lessons_used": len(learned)}
                backlog = view(add_version(db, document_id, content))
                log(user_id, project_id, "backlog", backlog, run_id, handler.last_trace_id)
                yield sse({"backlog": backlog})
        except Exception:
            logging.exception("backlog generation failed")
            yield sse({"error": "Backlog generation failed"})

    return StreamingResponse(events(), media_type="text/event-stream")


class Change(BaseModel):
    version: int
    status: Literal["proposed", "approved", "rejected"] | None = None
    title: str | None = Field(None, min_length=3, max_length=1000)
    criteria: list[str] | None = Field(None, max_length=12)


@router.post("/backlog/items/{item_id}")
def change_item(
    item_id: str,
    change: Change,
    document: Document = Depends(owned_document),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    backlog = latest(session, document.id)
    if backlog is None or backlog.version != change.version:
        raise HTTPException(409, "The backlog changed. Reload the page")
    items = [dict(i) for i in backlog.content["items"]]
    target = next((i for i in items if i["id"] == item_id), None)
    if target is None:
        raise HTTPException(404, "Item not found")
    edits = change.model_dump(exclude={"version"}, exclude_none=True)
    if target["type"] == "story":
        if "title" in edits and not STORY.match(edits["title"]):
            raise HTTPException(422, "Use: As a <persona>, I want <goal> so that <benefit>")
        criteria = edits.get("criteria")
        if criteria is not None and (
            len(criteria) < 2 or not all(CRITERION.match(c) for c in criteria)
        ):
            raise HTTPException(422, "Give at least two Given/When/Then criteria")
    target.update(edits)
    log(user.id, document.project_id, "human_edit", {"item": item_id, **edits})
    return view(add_version(session, document.id, {**backlog.content, "items": items}))
