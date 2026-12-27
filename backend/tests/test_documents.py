import io

from docx import Document as Docx
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.main import app
from app.parsing import MAX_CHARS, chunk_file, split
from tests.test_access import sign_up


def test_markdown_keeps_heading_path_and_ignores_code_comments():
    chunks = chunk_file(".md", b"# A\n## B\ntext\n```\n# not a heading\n```")
    assert [path for path, _ in chunks] == ["A > B"]


def test_docx_headings_and_tables():
    doc = Docx()
    doc.add_heading("Loans", 1)
    doc.add_table(rows=1, cols=2).rows[0].cells[0].text = "Limit"
    buffer = io.BytesIO()
    doc.save(buffer)
    [(path, text)] = chunk_file(".docx", buffer.getvalue())
    assert path == "Loans" and "| Limit |" in text


def test_pdf_numbered_headings():
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(72, 800, "2.1 Loans")
    page.drawString(72, 780, "Members borrow books.")
    page.save()
    assert chunk_file(".pdf", buffer.getvalue()) == [("2.1 Loans", "Members borrow books.")]


def test_long_text_is_split():
    assert all(len(part) <= MAX_CHARS for part in split("x" * 4000))


def test_other_users_cannot_read_documents():
    with TestClient(app) as client:
        owner = sign_up(client, "carol@example.com")
        other = sign_up(client, "dan@example.com")
        mine = client.post("/projects", json={"name": "A"}, headers=owner).json()["id"]
        theirs = client.post("/projects", json={"name": "B"}, headers=other).json()["id"]
        url = f"/projects/{mine}/documents"
        files = {"file": ("s.md", b"# A\ntext")}
        doc = client.post(url, files=files, headers=owner).json()["id"]

        assert client.get(f"{url}/{doc}/chunks", headers=owner).status_code == 200
        assert client.get(f"{url}/{doc}/chunks", headers=other).status_code == 404
        # Own project, someone else's document ID.
        sneaky = f"/projects/{theirs}/documents/{doc}/chunks"
        assert client.get(sneaky, headers=other).status_code == 404
