import os

from langchain_ollama import OllamaEmbeddings
from ollama import Client

MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
DIMENSIONS = 768


def pull_model() -> None:
    Client(host=BASE_URL).pull(MODEL)


def embed(texts: list[str], kind: str = "document") -> list[list[float]]:
    # nomic-embed-text expects a task prefix.
    model = OllamaEmbeddings(model=MODEL, base_url=BASE_URL)
    return model.embed_documents([f"search_{kind}: {t}" for t in texts])
