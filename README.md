# Agentic Project Management

Needs Docker (Compose 2.20+), Python 3.11+, and roughly 16 GB RAM for the full stack.

```bash
python scripts/init_env.py
docker compose up --build
curl -X POST localhost:8000/chat -H 'Content-Type: application/json' -d '{"prompt":"Say hello"}'
```

Chat UI: http://localhost:5173

The first start downloads the images and the model. Then open http://localhost:3000
and sign in with the `LANGFUSE_INIT_USER_*` values from `.env` to see the trace.

Tests: `cd backend && pip install -r requirements.txt && python -m pytest`
