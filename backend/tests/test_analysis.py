from fastapi.testclient import TestClient

from app.analysis import (
    PREFIXES,
    Analysis,
    Item,
    Questions,
    Review,
    build_analysis_graph,
    finalise,
)
from app.main import app
from tests.test_access import sign_up


def empty(**fields):
    return Analysis(**{name: fields.get(name, []) for name in PREFIXES})


def test_reflection_loop_is_bounded_and_keeps_findings():
    calls = []

    def fake(schema, system, user, config=None):
        calls.append(schema)
        if schema is Questions:
            return Questions(questions=[])
        return Review(findings=["missed limit"]) if schema is Review else empty()

    state = build_analysis_graph(fake).invoke({"spec": "x", "guidelines": "y"})
    assert calls.count(Analysis) == 3 and calls.count(Review) == 3
    assert state["findings"] == ["missed limit"]


def test_accepted_analysis_stops_after_one_pass():
    def fake(schema, system, user, config=None):
        if schema is Questions:
            return Questions(questions=[])
        return Review(findings=[]) if schema is Review else empty()

    assert build_analysis_graph(fake).invoke({"spec": "x", "guidelines": "y"})["revisions"] == 0


def test_ids_and_unknown_sources():
    analysis = empty(functional=[Item(text="a", source="S1"), Item(text="b", source="S9")])
    items = finalise(analysis, {"S1": "Loans"})["functional"]
    assert [(i["id"], i["section"]) for i in items] == [
        ("FR1", "Loans"), ("FR2", "source not verified")
    ]


def test_questions_pause_the_run_and_answers_resume_it(monkeypatch):
    seen = []

    def fake(schema, system, user, config=None):
        seen.append(user)
        if schema is Questions:
            return Questions(questions=["When are holidays?"])
        return Review(findings=[]) if schema is Review else empty()

    monkeypatch.setattr("app.analysis.call_model", fake)
    with TestClient(app) as client:
        auth = sign_up(client, "gina@example.com")
        other = sign_up(client, "hugo@example.com")
        project = client.post("/projects", json={"name": "A"}, headers=auth).json()["id"]
        files = {"file": ("s.md", b"# Loans\nmore books in holidays")}
        base = f"/projects/{project}/documents"
        doc = client.post(base, files=files, headers=auth).json()["id"]

        client.post(f"{base}/{doc}/analyse", headers=auth)
        run_id = client.get(f"{base}/{doc}/pending", headers=auth).json()["pending"]["run_id"]
        url = f"{base}/{doc}/analyses/{run_id}/answers"
        body = {"answers": ["July and August"]}
        assert client.post(url, json=body, headers=other).status_code == 404
        assert '"pending": null' in client.post(url, json=body, headers=auth).text
        assert "July and August" in seen[-1]
        assert client.post(url, json=body, headers=auth).status_code == 409
