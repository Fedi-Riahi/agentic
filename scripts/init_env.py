"""Create .env with random secrets. Never overwrites an existing file."""
import secrets
from pathlib import Path

env = Path(__file__).resolve().parent.parent / ".env"
if env.exists():
    raise SystemExit(".env already exists")

values = {
    "AUTH_SECRET": secrets.token_hex(32),
    "OLLAMA_MODEL": "qwen2.5:3b",
    "APP_DB_PASSWORD": secrets.token_hex(16),
    "POSTGRES_PASSWORD": (pg := secrets.token_hex(16)),
    "DATABASE_URL": f"postgresql://postgres:{pg}@postgres:5432/postgres",
    "SALT": secrets.token_hex(16),
    "ENCRYPTION_KEY": secrets.token_hex(32),
    "NEXTAUTH_SECRET": secrets.token_hex(32),
    "CLICKHOUSE_PASSWORD": secrets.token_hex(16),
    "MINIO_ROOT_PASSWORD": (minio := secrets.token_hex(16)),
    "LANGFUSE_S3_EVENT_UPLOAD_SECRET_ACCESS_KEY": minio,
    "LANGFUSE_S3_MEDIA_UPLOAD_SECRET_ACCESS_KEY": minio,
    "LANGFUSE_S3_BATCH_EXPORT_SECRET_ACCESS_KEY": minio,
    "REDIS_AUTH": secrets.token_hex(16),
    "TELEMETRY_ENABLED": "false",
    "LANGFUSE_INIT_ORG_ID": "local",
    "LANGFUSE_INIT_PROJECT_ID": "agentic-pm",
    "LANGFUSE_INIT_USER_EMAIL": "admin@example.com",
    "LANGFUSE_INIT_USER_NAME": "admin",
    "LANGFUSE_INIT_USER_PASSWORD": secrets.token_urlsafe(16),
    "LANGFUSE_INIT_PROJECT_PUBLIC_KEY": (pk := "pk-lf-" + secrets.token_hex(16)),
    "LANGFUSE_INIT_PROJECT_SECRET_KEY": (sk := "sk-lf-" + secrets.token_hex(16)),
    "LANGFUSE_PUBLIC_KEY": pk,
    "LANGFUSE_SECRET_KEY": sk,
}
env.write_text("".join(f"{k}={v}\n" for k, v in values.items()))
print("Wrote .env")
