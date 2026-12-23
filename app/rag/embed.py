"""Turns text into vectors with a local FastEmbed model.

The model is loaded once on first use, then kept. BGE models expect a short
instruction in front of a search query, but not in front of a stored passage.
"""

from functools import lru_cache

from app.core.config import settings

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder:
    """A small wrapper so tests can replace the model with a stub."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or settings.embedding_model
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(model_name=self.model_name)
        return self._model

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        vectors = list(self.model.query_embed([text]))
        if not vectors:
            vectors = list(self.model.embed([QUERY_PREFIX + text]))
        return vectors[0].tolist()


@lru_cache(maxsize=1)
def default_embedder() -> Embedder:
    return Embedder()
