from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import create_token, current_user, hash_password, verify_password
from app.db import Project, Thread, User, get_session

router = APIRouter()


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=128)


class Named(BaseModel):
    name: str = Field(min_length=1, max_length=120)


@router.post("/auth/register", status_code=201)
def register(body: Credentials, session: Session = Depends(get_session)) -> dict:
    user = User(email=body.email.lower(), password_hash=hash_password(body.password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        raise HTTPException(409, "That email is already registered") from None
    return {"token": create_token(user.id)}


@router.post("/auth/login")
def login(body: Credentials, session: Session = Depends(get_session)) -> dict:
    user = session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return {"token": create_token(user.id)}


def owned_project(
    project_id: str,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
) -> Project:
    project = session.get(Project, project_id)
    # 404 rather than 403, so other users' project IDs are not confirmed.
    if project is None or project.owner_id != user.id:
        raise HTTPException(404, "Project not found")
    return project


@router.get("/projects")
def list_projects(
    user: User = Depends(current_user), session: Session = Depends(get_session)
) -> list[dict]:
    rows = session.scalars(select(Project).where(Project.owner_id == user.id))
    return [{"id": p.id, "name": p.name} for p in rows]


@router.post("/projects", status_code=201)
def create_project(
    body: Named,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
) -> dict:
    project = Project(owner_id=user.id, name=body.name)
    session.add(project)
    session.commit()
    return {"id": project.id, "name": project.name}


@router.get("/projects/{project_id}/threads")
def list_threads(
    project: Project = Depends(owned_project), session: Session = Depends(get_session)
) -> list[dict]:
    rows = session.scalars(select(Thread).where(Thread.project_id == project.id))
    return [{"id": t.id, "name": t.title} for t in rows]


@router.post("/projects/{project_id}/threads", status_code=201)
def create_thread(
    body: Named,
    project: Project = Depends(owned_project),
    session: Session = Depends(get_session),
) -> dict:
    thread = Thread(project_id=project.id, title=body.name)
    session.add(thread)
    session.commit()
    return {"id": thread.id, "name": thread.title}
