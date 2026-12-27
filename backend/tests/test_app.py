from fastapi.testclient import TestClient
from langchain_core.language_models import FakeListChatModel

from app.auth import current_user
from app.db import User
from app.graph import build_graph
from app.main import app


def test_health():
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_graph_returns_model_answer():
    graph = build_graph(FakeListChatModel(responses=["pong"]))
    assert graph.invoke({"prompt": "ping"})["answer"] == "pong"


def test_stream_sends_tokens_then_done(monkeypatch):
    fake = build_graph(FakeListChatModel(responses=["pong"]))
    monkeypatch.setattr("app.main.graph", fake)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User(id="u1"))
    body = TestClient(app).post("/chat/stream", json={"prompt": "ping"}).text
    assert '"token"' in body
    assert '"done": true' in body
