from fastapi.testclient import TestClient

from app.main import app
from app.retrieval import seed_guidelines
from tests.test_access import sign_up


def test_search_ranks_and_stays_inside_the_project():
    with TestClient(app) as client:
        seed_guidelines()
        erin = sign_up(client, "erin@example.com")
        fred = sign_up(client, "fred@example.com")
        mine = client.post("/projects", json={"name": "A"}, headers=erin).json()["id"]
        theirs = client.post("/projects", json={"name": "B"}, headers=fred).json()["id"]
        files = {"file": ("s.md", b"# Search\nby title\n# Loans\nloan limit is 3")}
        client.post(f"/projects/{mine}/documents", files=files, headers=erin)

        url = f"/projects/{mine}/search?q=loan"
        result = client.get(url, headers=erin).json()
        assert result["specification"][0]["title"] == "Loans"
        assert result["guidelines"][0]["source"] == "scrum-guidelines.md"
        assert client.get(url, headers=fred).status_code == 404
        other = client.get(f"/projects/{theirs}/search?q=loan", headers=fred).json()
        assert other["specification"] == []
