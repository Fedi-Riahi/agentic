from fastapi.testclient import TestClient
from langchain_core.language_models import FakeListChatModel

from app.main import app
from tests.test_access import sign_up


def test_health():
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_chat_is_saved_per_thread_and_private(monkeypatch):
    fake = FakeListChatModel(responses=["pong"])
    monkeypatch.setattr("app.chat_routes.default_llm", lambda: fake)
    with TestClient(app) as client:
        auth = sign_up(client, "mia@example.com")
        other = sign_up(client, "noa@example.com")
        project = client.post("/projects", json={"name": "A"}, headers=auth).json()["id"]
        base = f"/projects/{project}/threads"
        thread = client.post(base, json={"name": "t"}, headers=auth).json()["id"]
        url = f"{base}/{thread}"

        client.post(f"{url}/chat", json={"prompt": "ping"}, headers=auth)
        saved = client.get(f"{url}/messages", headers=auth).json()
        assert [m["text"] for m in saved] == ["ping", "pong"]
        assert client.get(f"{url}/messages", headers=other).status_code == 404
        rating = {"target": "chat", "target_id": thread, "rating": 1}
        feedback = f"/projects/{project}/feedback"
        assert client.post(feedback, json=rating, headers=auth).status_code == 201
        assert client.post(feedback, json=rating, headers=other).status_code == 404
