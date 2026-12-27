import logging
from pathlib import PurePath

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import embeddings, retrieval
from app.db import Chunk, ChunkEmbedding, Document, Project, get_session, new_id
from app.parsing import PARSERS, chunk_file
from app.routes import owned_project

router = APIRouter(prefix="/projects/{project_id}/documents")
MAX_BYTES = 5 * 1024 * 1024


@router.post("", status_code=201)
def upload(
    file: UploadFile,
    project: Project = Depends(owned_project),
    session: Session = Depends(get_session),
) -> dict:
    name = PurePath(file.filename or "").name[:200]
    suffix = PurePath(name).suffix.lower()
    if suffix not in PARSERS:
        raise HTTPException(415, "Upload a PDF, DOCX or Markdown file")
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB")
    try:
        chunks = chunk_file(suffix, data)
    except Exception:
        logging.exception("parsing failed")
        raise HTTPException(422, "The file could not be read") from None
    if not chunks:
        raise HTTPException(422, "No text found. Scanned PDFs are not supported")
    try:
        vectors = embeddings.embed([f"{section}\n{text}" for section, text in chunks])
    except Exception:
        logging.exception("embedding failed")
        raise HTTPException(503, "The embedding model is unavailable") from None
    document = Document(project_id=project.id, name=name)
    session.add(document)
    session.flush()
    rows = [
        Chunk(id=new_id(), document_id=document.id, position=i, section=section[:500], text=text)
        for i, (section, text) in enumerate(chunks)
    ]
    session.add_all(rows)
    session.flush()
    session.add_all(
        ChunkEmbedding(chunk_id=row.id, embedding=vector)
        for row, vector in zip(rows, vectors, strict=True)
    )
    session.commit()
    return {"id": document.id, "name": name}


@router.get("")
def list_documents(
    project: Project = Depends(owned_project), session: Session = Depends(get_session)
) -> list[dict]:
    rows = session.scalars(select(Document).where(Document.project_id == project.id))
    return [{"id": d.id, "name": d.name} for d in rows]


@router.get("/{document_id}/chunks")
def list_chunks(
    document_id: str,
    project: Project = Depends(owned_project),
    session: Session = Depends(get_session),
) -> list[dict]:
    document = session.get(Document, document_id)
    if document is None or document.project_id != project.id:
        raise HTTPException(404, "Document not found")
    rows = session.scalars(
        select(Chunk).where(Chunk.document_id == document.id).order_by(Chunk.position)
    )
    return [{"section": c.section, "text": c.text} for c in rows]


search_router = APIRouter()


@search_router.get("/projects/{project_id}/search")
def search(
    q: str,
    project: Project = Depends(owned_project),
    session: Session = Depends(get_session),
) -> dict:
    return retrieval.search(session, project.id, q[:500])
