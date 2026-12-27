import os
import tempfile

import pytest

os.environ["APP_DB_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["AUTH_SECRET"] = "test-secret-" * 4


@pytest.fixture(autouse=True)
def fake_embeddings(monkeypatch):
    def embed(texts, kind="document"):
        return [[float("loan" in t.lower()), 1.0] + [0.0] * 766 for t in texts]

    monkeypatch.setattr("app.embeddings.embed", embed)
