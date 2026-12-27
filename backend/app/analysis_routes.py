import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from langfuse import propagate_attributes
from langfuse.langchain import CallbackHandler
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import retrieval
from app.analysis import Analysis, build_analysis_graph, finalise
from app.auth import current_user
from app.checkpoints import checkpointer
from app.records import log, recall, remember
from app.db import AnalysisRecord, Chunk, Document, Project, User, engine, get_session, new_id
from app.routes import owned_project
from app.safety import clean

router = APIRouter()
MAX_SPEC_CHARS = 14000  # keeps the prompt inside the model's context window


def sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


class Answers(BaseModel):
    answers: list[str] = Field(max_length=5)


def owned_document(
    document_id: str,
    project: Project = Depends(owned_project),
    session: Session = Depends(get_session),
) -> Document:
    document = session.get(Document, document_id)
    if document is None or document.project_id != project.id:
        raise HTTPException(404, "Document not found")
    return document


def save(run_id: str, document_id: str, result: dict) -> None:
    with Session(engine) as db:
        db.merge(AnalysisRecord(id=run_id, document_id=document_id, result=result))
        db.commit()


async def run(graph_input, run_id: str, document: tuple, user_id: str, on_error=None):
    """Run or resume one workflow, streaming progress. run_id is the thread ID."""
    document_id, project_id = document
    handler = CallbackHandler()
    try:
        async with checkpointer() as saver:
            graph = build_analysis_graph(checkpointer=saver)
            config = {"configurable": {"thread_id": run_id}, "callbacks": [handler]}
            yield sse({"stage": "Working on the analysis"})
            with propagate_attributes(session_id=run_id, user_id=user_id):
                async for update in graph.astream(graph_input, config, stream_mode="updates"):
                    node = next(iter(update))
                    stage = {"analyst": "Critic is reviewing", "critic": "Next step",
                             "questions": "Preparing questions"}.get(node)
                    if stage:
                        yield sse({"stage": stage})
            state = (await graph.aget_state(config)).values
            waiting = bool((await graph.aget_state(config)).next)
        result = finalise(Analysis.model_validate(state["analysis"]), state["sections"])
        result["unresolved"] = state["findings"]
        result["guidelines_used"] = state["guideline_titles"]
        result["warnings"] = state.get("warnings", [])
        pending = {"run_id": run_id, "questions": state["questions"]} if waiting else None
        save(run_id, document_id, {"result": result, "pending": pending})
        log(user_id, project_id, "analysis", {"result": result}, run_id, handler.last_trace_id)
        yield sse({"result": result, "pending": pending})
    except Exception:
        logging.exception("analysis failed")
        if on_error:
            save(run_id, document_id, on_error)
        yield sse({"error": "The analysis failed"})


@router.post("/projects/{project_id}/documents/{document_id}/analyse")
def analyse(
    document: Document = Depends(owned_document),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
) -> StreamingResponse:
    chunks = list(session.scalars(
        select(Chunk).where(Chunk.document_id == document.id).order_by(Chunk.position)
    ))
    spec = "\n\n".join(f"[S{i}] {c.section}\n{c.text}" for i, c in enumerate(chunks, 1))
    spec, warnings = clean(spec)
    if len(spec) > MAX_SPEC_CHARS:
        raise HTTPException(413, "This specification is too long to analyse for now")
    sections = {f"S{i}": c.section for i, c in enumerate(chunks, 1)}
    sections |= {f"Q{i}": f"Clarification answer {i}" for i in range(1, 6)}
    for i, fact in enumerate(recall(user.id, document.project_id), 1):
        entry = f"\n\n[K{i}] Earlier client answer\n{fact}"
        if len(spec) + len(entry) <= MAX_SPEC_CHARS:
            spec += entry
            sections[f"K{i}"] = "Saved client answer"
    guides = retrieval.guidelines(session, "ambiguity, contradiction, missing information")
    state = {
        "spec": spec, "sections": sections, "warnings": warnings,
        "guidelines": "\n".join(g.text for g in guides),
        "guideline_titles": [g.title for g in guides],
    }
    events = run(state, new_id(), (document.id, document.project_id), user.id)
    return StreamingResponse(events, media_type="text/event-stream")


@router.get("/projects/{project_id}/documents/{document_id}/pending")
def pending_analysis(
    document: Document = Depends(owned_document), session: Session = Depends(get_session)
) -> dict:
    rows = session.scalars(
        select(AnalysisRecord).where(AnalysisRecord.document_id == document.id)
    )
    return next((r.result for r in rows if r.result.get("pending")), {})


@router.post("/projects/{project_id}/documents/{document_id}/analyses/{run_id}/answers")
def answer(
    run_id: str,
    body: Answers,
    document: Document = Depends(owned_document),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
) -> StreamingResponse:
    record = session.get(AnalysisRecord, run_id)
    if record is None or record.document_id != document.id:
        raise HTTPException(404, "Analysis not found")
    previous = record.result
    if not previous.get("pending"):
        raise HTTPException(409, "These questions were already answered")
    if len(body.answers) != len(previous["pending"]["questions"]):
        raise HTTPException(422, "Send one answer per question")
    save(run_id, document.id, {**previous, "pending": None})  # blocks a double submit
    answers = [a[:1000] for a in body.answers]
    for question, reply in zip(previous["pending"]["questions"], answers):
        if reply.strip():
            remember(user.id, document.project_id, question, reply)
    log(user.id, document.project_id, "clarification_answers", {"answers": answers}, run_id)
    ids = (document.id, document.project_id)
    events = run(Command(resume=answers), run_id, ids, user.id, on_error=previous)
    return StreamingResponse(events, media_type="text/event-stream")
