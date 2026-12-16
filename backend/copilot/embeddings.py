"""Embeddings from the provider, with a JSON cache committed to the repository.

The cache key is a hash of (model, dimensions, text). Seeding reads vectors
from the cache, so a reset does not need the provider. Only questions asked
live call the provider.
"""

import hashlib
import json
from pathlib import Path

from openai import OpenAI

from copilot.config import Settings


def cache_key(model: str, dimensions: int, text: str) -> str:
    return hashlib.sha256(f"{model}|{dimensions}|{text}".encode()).hexdigest()


class EmbeddingCache:
    def __init__(self, path: Path):
        self.path = path
        self.vectors: dict[str, list[float]] = json.loads(path.read_text()) if path.exists() else {}

    def get(self, key: str) -> list[float] | None:
        return self.vectors.get(key)

    def put(self, key: str, vector: list[float]) -> None:
        self.vectors[key] = vector

    def save(self) -> None:
        # Sorted keys keep the file diff stable between runs.
        self.path.write_text(json.dumps(self.vectors, sort_keys=True) + "\n")


def embed_texts(settings: Settings, texts: list[str]) -> list[list[float]]:
    """Call the provider once for a batch of texts."""
    if settings.openai_api_key is None:
        raise RuntimeError("OPENAI_API_KEY is missing in .env")
    client = OpenAI(api_key=settings.openai_api_key.get_secret_value())
    response = client.embeddings.create(
        model=settings.embedding_model, input=texts, dimensions=settings.embedding_dimensions
    )
    return [item.embedding for item in response.data]
