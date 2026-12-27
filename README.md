# Agentic Project Management

Turns a client specification (PDF, DOCX, Markdown) into a traceable Scrum backlog,
asks clarification questions, and publishes approved items to GitHub Issues.
Runs locally with Ollama.

## Requirements
- Docker with Compose 2.20 or later; Python 3.11 or later
- About 16 GB RAM (developed on Windows with a 6 GB NVIDIA GPU)
- The Compose file as configured for an NVIDIA GPU needs the NVIDIA driver.
  Without one, remove the `deploy:` block under `ollama`.

## Install and start
```bash
python scripts/init_env.py     # writes .env with random secrets, once
docker compose up --build -d
```
The first start downloads images and models, so it takes a while.

| Service | Address |
|---|---|
| Application | http://localhost:5173 |
| API | http://localhost:8000 |
| Langfuse (traces) | http://localhost:3000, sign in with `LANGFUSE_INIT_USER_*` from `.env` |

## Use
1. Create an account and a project.
2. Upload a specification (try `samples/library-spec.md`).
3. **Analyse this document**, then answer the questions.
4. **Generate backlog**, then edit, approve or reject items.
5. **Preview tickets**, then publish or cancel.

## GitHub publication (optional)
Create a fine-grained token limited to one repository, with Issues read and write.
Add to `.env`, then run `docker compose up -d`:
```
GITHUB_REPO=owner/repository
GITHUB_TOKEN=...
PUBLISH_ALLOWED_EMAIL=your-app-login@example.com
```

## Configuration
`OLLAMA_MODEL` (default `qwen2.5:3b`) and `EMBED_MODEL` (default `nomic-embed-text`).
Compose pulls the chat model; the backend pulls the embedding model.

## Tests and evaluation
```bash
cd backend && pip install -r requirements.txt && python -m pytest -q
cd .. && python scripts/evaluate.py     # needs the running application
```
Tests use SQLite and fake models, so they do not cover Postgres, Ollama or GitHub.
Set `EVAL_EMAIL` and `EVAL_PASSWORD` to evaluate with an account's learned corrections.

## Known limitations
- Specifications over about 14,000 characters are not analysed.
- PDF headings are guessed from numbering; scanned PDFs are not supported.
- The injection filter is pattern-based and misses indirectly worded instructions.
- Epics are not published; subtasks become checklists inside story issues.
- Database tables are created at start-up, without migrations.
- The login token is stored in browser localStorage.
- Some container images are not pinned to exact versions.

## Troubleshooting
- `docker compose ps -a` shows what failed; then `docker compose logs <service>`.
- `docker compose down -v` deletes all data, including accounts and models.