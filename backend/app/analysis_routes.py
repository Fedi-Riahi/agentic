import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from langfuse import propagate_attributes
from langfuse.langchain import CallbackHandler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import retrieval
from app.analysis import build_analysis_graph, finalise
from app.auth import current_user
from app.db import AnalysisRecord, Chunk, Document, Project, User, engine, get_session, new_id
from app.routes import owned_project

router = APIRouter()
graph = build_analysis_graph()
MAX_SPEC_CHARS = 14000  # keeps the prompt inside the model's context window


def sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


@router.post("/projects/{project_id}/documents/{document_id}/analyse")
def analyse(
    document_id: str,
    project: Project = Depends(owned_project),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
) -> StreamingResponse:
    document = session.get(Document, document_id)
    if document is None or document.project_id != project.id:
        raise HTTPException(404, "Document not found")
    chunks = list(session.scalars(
        select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.position)
    ))
    spec = "\n\n".join(f"[S{i}] {c.section}\n{c.text}" for i, c in enumerate(chunks, 1))
    if len(spec) > MAX_SPEC_CHARS:
        raise HTTPException(413, "This specification is too long to analyse for now")
    sections = {f"S{i}": c.section for i, c in enumerate(chunks, 1)}
    guides = retrieval.guidelines(session, "ambiguity, contradiction, missing information")
    user_id, run_id = user.id, new_id()

    async def events():
        state = {"spec": spec, "guidelines": "\n".join(g.text for g in guides)}
        try:
            yield sse({"stage": "Analyst is reading the specification"})
            with propagate_attributes(session_id=run_id, user_id=user_id):
                async for update in graph.astream(
                    state, config={"callbacks": [CallbackHandler()]}, stream_mode="updates"
                ):
                    for node, change in update.items():
                        state.update(change)
                        if node == "analyst":
                            yield sse({"stage": "Critic is reviewing the analysis"})
                        elif change["findings"] and state["revisions"] < 2:
                            yield sse({"stage": "Analyst is revising"})
            result = finalise(state["analysis"], sections)
            result["unresolved"] = state["findings"]
            result["guidelines_used"] = [g.title for g in guides]
            with Session(engine) as db:
                db.add(AnalysisRecord(id=run_id, document_id=document_id, result=result))
                db.commit()
            yield sse({"result": result})
        except Exception:
            logging.exception("analysis failed")
            yield sse({"error": "The analysis failed"})

    return StreamingResponse(events(), media_type="text/event-stream")
