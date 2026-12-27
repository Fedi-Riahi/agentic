import logging
import os

from fastapi import APIRouter, Depends, HTTPException
from langfuse import propagate_attributes
from langfuse.langchain import CallbackHandler
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.analysis_routes import owned_document
from app.auth import current_user
from app.backlog_routes import latest
from app.checkpoints import checkpointer
from app.records import log
from app.db import Document, Publication, User, get_session, new_id
from app.publishing import build_publish_graph, tickets

router = APIRouter(prefix="/projects/{project_id}/documents/{document_id}/publications")


def publisher_user(user: User = Depends(current_user)) -> User:
    # One shared GitHub token, so only its owner may publish.
    if user.email != os.getenv("PUBLISH_ALLOWED_EMAIL", "").lower():
        raise HTTPException(403, "This account is not allowed to publish")
    if not (os.getenv("GITHUB_TOKEN") and "/" in os.getenv("GITHUB_REPO", "")):
        raise HTTPException(503, "Set GITHUB_TOKEN and GITHUB_REPO in .env")
    return user


@router.post("")
async def preview(
    document: Document = Depends(owned_document),
    user: User = Depends(publisher_user),
    session: Session = Depends(get_session),
) -> dict:
    backlog = latest(session, document.id)
    past = session.scalars(select(Publication).where(Publication.document_id == document.id))
    # Unknown outcomes count as published, to avoid duplicate tickets.
    done = {r["item"] for p in past for r in p.results
            if r["ok"] or r["detail"].startswith("Unknown")}
    batch = tickets(backlog.content["items"], done) if backlog else []
    if not batch:
        raise HTTPException(409, "Approve at least one unpublished story, enabler or spike")
    publication = Publication(id=new_id(), document_id=document.id, status="pending", results=[])
    session.add(publication)
    session.commit()
    async with checkpointer() as saver:
        config = {"configurable": {"thread_id": publication.id}}
        await build_publish_graph(saver).ainvoke({"tickets": batch}, config)
    return {"id": publication.id, "repo": os.environ["GITHUB_REPO"], "tickets": batch}


class Decision(BaseModel):
    approved: bool


@router.post("/{publication_id}")
async def decide(
    publication_id: str,
    body: Decision,
    document: Document = Depends(owned_document),
    user: User = Depends(publisher_user),
    session: Session = Depends(get_session),
) -> dict:
    # Atomic claim: a double click or replay cannot publish twice.
    claimed = session.execute(
        update(Publication)
        .where(Publication.id == publication_id, Publication.document_id == document.id,
               Publication.status == "pending")
        .values(status="publishing" if body.approved else "rejected")
    ).rowcount
    session.commit()
    if not claimed:
        raise HTTPException(409, "This preview is no longer pending")
    publication = session.get(Publication, publication_id)
    log(user.id, document.project_id, "approval", {"approved": body.approved}, publication_id)
    handler = CallbackHandler()
    try:
        async with checkpointer() as saver:
            config = {"configurable": {"thread_id": publication_id},
                      "callbacks": [handler]}
            with propagate_attributes(session_id=publication_id, user_id=user.id):
                state = await build_publish_graph(saver).ainvoke(
                    Command(resume=body.approved), config
                )
    except Exception:
        logging.exception("publication failed")
        publication.status = "failed"
        session.commit()
        raise HTTPException(502, "Publication failed. Check GitHub before retrying") from None
    if body.approved:
        publication.status, publication.results = "done", state["results"]
        session.commit()
        log(user.id, document.project_id, "tool_result",
            {"tool": "issue_write", "results": state["results"]}, publication_id,
            handler.last_trace_id)
    return {"status": publication.status, "results": publication.results}
