from fastapi.testclient import TestClient

from app.analysis import PREFIXES
from app.backlog import Criterion, Enablers, Epics, Story, build_backlog_graph
from app.db import AnalysisRecord, engine, new_id
from app.main import app
from tests.test_access import sign_up


def fake(schema, system, user, config=None):
    if schema is Epics:
        return Epics(epics=[])
    if schema is Enablers:
        return Enablers(enablers=[])
    criterion = Criterion(given="a member", when="they borrow", then="it is saved")
    return Story(persona="member", goal="to borrow", benefit="I can read",
                 criteria=[criterion, criterion], subtasks=["API"])


ANALYSIS = {name: [] for name in PREFIXES} | {
    "functional": [{"id": "FR1", "text": "borrow", "section": "Loans"}]
}


def test_every_story_is_traceable():
    state = build_backlog_graph(fake).invoke({"analysis": ANALYSIS, "guidelines": ""})
    assert [i["type"] for i in state["items"]] == ["epic", "story", "subtask"]
    assert all(i["requirements"] == ["FR1"] and i["sections"] == ["Loans"]
               for i in state["items"])


def test_generate_edit_and_isolation(monkeypatch):
    from sqlalchemy.orm import Session

    monkeypatch.setattr("app.analysis.call_model", fake)
    with TestClient(app) as client:
        auth = sign_up(client, "ivy@example.com")
        other = sign_up(client, "jack@example.com")
        project = client.post("/projects", json={"name": "A"}, headers=auth).json()["id"]
        base = f"/projects/{project}/documents"
        files = {"file": ("s.md", b"# Loans\nborrow")}
        doc = client.post(base, files=files, headers=auth).json()["id"]
        with Session(engine) as db:
            result = {"result": ANALYSIS, "pending": None}
            db.add(AnalysisRecord(id=new_id(), document_id=doc, result=result))
            db.commit()
        url = f"{base}/{doc}/backlog"

        client.post(url, headers=auth)
        assert client.get(url, headers=auth).json()["version"] == 1
        assert client.get(url, headers=other).status_code == 404
        item = f"{url}/items/STORY-1"
        bad = {"version": 1, "title": "Borrow books"}
        assert client.post(item, json=bad, headers=auth).status_code == 422
        approve = {"version": 1, "status": "approved"}
        assert client.post(item, json=approve, headers=auth).json()["version"] == 2
        assert client.post(item, json=approve, headers=auth).status_code == 409
