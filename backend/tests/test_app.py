from fastapi.testclient import TestClient
from langchain_core.language_models import FakeListChatModel

from app.graph import build_graph
from app.main import app


def test_health():
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_graph_returns_model_answer():
    graph = build_graph(FakeListChatModel(responses=["pong"]))
    assert graph.invoke({"prompt": "ping"})["answer"] == "pong"
