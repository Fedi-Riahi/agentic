from fastapi.testclient import TestClient

from app.main import app


def sign_up(client, email):
    body = {"email": email, "password": "password123"}
    token = client.post("/auth/register", json=body).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_users_cannot_reach_each_others_projects():
    with TestClient(app) as client:
        alice = sign_up(client, "alice@example.com")
        bob = sign_up(client, "bob@example.com")
        project = client.post("/projects", json={"name": "A"}, headers=alice).json()
        url = f"/projects/{project['id']}/threads"

        assert client.get("/projects", headers=bob).json() == []
        assert client.get(url, headers=bob).status_code == 404
        assert client.post(url, json={"name": "x"}, headers=bob).status_code == 404
        assert client.get(url, headers=alice).status_code == 200


def test_authentication_is_required():
    with TestClient(app) as client:
        assert client.get("/projects").status_code == 401
        assert client.post("/chat/stream", json={"prompt": "hi"}).status_code == 401
        bad = {"email": "nobody@example.com", "password": "password123"}
        assert client.post("/auth/login", json=bad).status_code == 401
