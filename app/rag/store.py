"""ChromaDB storage and retrieval for document chunks."""

from dataclasses import dataclass
from functools import lru_cache, wraps

import chromadb

from app.core.config import settings
from app.rag.chunk import Chunk
from app.rag.embed import Embedder, default_embedder

COLLECTION_NAME = "documents"


class StoreUnavailableError(RuntimeError):
    """Raised when ChromaDB or the embedding model cannot be used."""


def guarded(method):
    """Turns any storage or embedding failure into one clear error."""

    @wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except StoreUnavailableError:
            raise
        except Exception as exc:
            raise StoreUnavailableError(f"{method.__name__} failed: {exc}") from exc

    return wrapper


@dataclass
class Match:
    """One retrieved chunk with its labels and similarity score."""

    text: str
    document_id: str
    filename: str
    doc_type: str
    section: str
    entry_id: str
    entry_title: str
    chunk_index: int
    score: float


class DocumentStore:
    """One collection for every document, filtered by doc_type at query time."""

    def __init__(self, path: str | None = None, embedder: Embedder | None = None):
        self.client = chromadb.PersistentClient(path=path or settings.chroma_dir)
        self.embedder = embedder or default_embedder()
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,
        )

    @guarded
    def add_document(
        self, document_id: str, filename: str, doc_type: str, chunks: list[Chunk]
    ) -> int:
        """Stores a document's chunks, replacing any earlier upload of the same id."""
        self.delete_document(document_id)
        if not chunks:
            return 0

        texts = [chunk.text for chunk in chunks]
        self.collection.add(
            ids=[f"{document_id}:{index}" for index in range(len(chunks))],
            documents=texts,
            embeddings=self.embedder.embed_passages(texts),
            metadatas=[
                {
                    "document_id": document_id,
                    "filename": filename,
                    "doc_type": doc_type,
                    "section": chunk.section,
                    "entry_id": chunk.entry_id,
                    "entry_title": chunk.entry_title,
                    "chunk_index": index,
                }
                for index, chunk in enumerate(chunks)
            ],
        )
        return len(chunks)

    @guarded
    def search(
        self, question: str, top_k: int | None = None, doc_type: str | None = None
    ) -> list[Match]:
        top_k = top_k or settings.retrieval_top_k
        if self.collection.count() == 0:
            return []

        result = self.collection.query(
            query_embeddings=[self.embedder.embed_query(question)],
            n_results=top_k,
            where={"doc_type": doc_type} if doc_type else None,
        )
        return _to_matches(result)

    @guarded
    def entry_chunks(self, document_id: str, entry_id: str) -> list[Match]:
        """The other chunks of the same job or project, so an answer sees it whole."""
        if not entry_id:
            return []
        result = self.collection.get(
            where={"$and": [{"document_id": document_id}, {"entry_id": entry_id}]},
            include=["documents", "metadatas"],
        )
        matches = [
            _match(text, metadata, score=0.0)
            for text, metadata in zip(result["documents"], result["metadatas"])
        ]
        return sorted(matches, key=lambda match: match.chunk_index)

    @guarded
    def list_documents(self) -> list[dict]:
        result = self.collection.get(include=["metadatas"])
        documents: dict[str, dict] = {}
        for metadata in result["metadatas"]:
            entry = documents.setdefault(
                metadata["document_id"],
                {
                    "document_id": metadata["document_id"],
                    "filename": metadata["filename"],
                    "doc_type": metadata["doc_type"],
                    "chunks": 0,
                },
            )
            entry["chunks"] += 1
        return sorted(documents.values(), key=lambda item: item["filename"])

    @guarded
    def delete_document(self, document_id: str) -> int:
        existing = self.collection.get(
            where={"document_id": document_id}, include=["metadatas"]
        )
        ids = existing["ids"]
        if ids:
            self.collection.delete(ids=ids)
        return len(ids)


def _match(text: str, metadata: dict, score: float) -> Match:
    return Match(
        text=text,
        document_id=str(metadata.get("document_id", "")),
        filename=str(metadata.get("filename", "")),
        doc_type=str(metadata.get("doc_type", "")),
        section=str(metadata.get("section", "")),
        entry_id=str(metadata.get("entry_id", "")),
        entry_title=str(metadata.get("entry_title", "")),
        chunk_index=int(metadata.get("chunk_index", 0)),
        score=score,
    )


def _to_matches(result: dict) -> list[Match]:
    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]
    matches = []
    for text, metadata, distance in zip(documents, metadatas, distances):
        # Cosine distance, so similarity is one minus the distance.
        matches.append(_match(text, metadata, score=round(1.0 - float(distance), 4)))
    return matches


@lru_cache(maxsize=1)
def default_store() -> DocumentStore:
    return DocumentStore()
