import os
import tempfile

os.environ["APP_DB_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["AUTH_SECRET"] = "test-secret-" * 4
