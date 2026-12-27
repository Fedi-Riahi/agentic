from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import Backlog, engine, new_id
from app.main import app
from tests.test_access import sign_up

STORY = {"id": "STORY-1", "type": "story", "parent": None, "title": "As a @bob",
         "requirements": ["FR1"], "sections": ["Loans"], "criteria": ["Given..."],
         "status": "approved"}


def test_nothing_is_written_without_approval(monkeypatch):
    sent = []

    async def fake(batch):
        sent.extend(batch)
        return [{"item": t["item"], "ok": True, "detail": "url"} for t in batch]

    monkeypatch.setattr("app.publishing.publish_to_github", fake)
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    monkeypatch.setenv("GITHUB_REPO", "me/test")
    monkeypatch.setenv("PUBLISH_ALLOWED_EMAIL", "kim@example.com")
    with TestClient(app) as client:
        auth = sign_up(client, "kim@example.com")
        other = sign_up(client, "lee@example.com")
        project = client.post("/projects", json={"name": "A"}, headers=auth).json()["id"]
        base = f"/projects/{project}/documents"
        files = {"file": ("s.md", b"# Loans\nborrow")}
        doc = client.post(base, files=files, headers=auth).json()["id"]
        with Session(engine) as db:
            db.add(Backlog(id=new_id(), document_id=doc, version=1,
                           content={"items": [STORY]}))
            db.commit()
        url = f"{base}/{doc}/publications"
        assert client.post(url, headers=other).status_code in (403, 404)

        first = client.post(url, headers=auth).json()
        assert "@bob" not in first["tickets"][0]["title"] and not sent
        client.post(f"{url}/{first['id']}", json={"approved": False}, headers=auth)
        assert not sent
        replay = client.post(f"{url}/{first['id']}", json={"approved": True}, headers=auth)
        assert replay.status_code == 409 and not sent

        second = client.post(url, headers=auth).json()
        client.post(f"{url}/{second['id']}", json={"approved": True}, headers=auth)
        assert len(sent) == 1
        assert client.post(url, headers=auth).status_code == 409  # no duplicates
