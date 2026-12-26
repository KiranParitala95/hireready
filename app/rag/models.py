"""Pydantic models for the document endpoints."""

from typing import Literal

from pydantic import BaseModel, Field

DocType = Literal["resume", "job_description"]


class RagAnswer(BaseModel):
    """What the model must return for a document question."""

    answer: str = Field(description="The answer, taken only from the sources given")
    used_sources: list[int] = Field(
        default_factory=list,
        description="Numbers of the sources the answer relies on",
    )
    answered_from_documents: bool = Field(
        description="False when the sources do not contain the answer"
    )


class SourceCitation(BaseModel):
    """One retrieved passage, shown so the user can check the answer."""

    source: int
    document_id: str
    filename: str
    doc_type: str
    section: str
    entry_title: str = ""
    score: float
    excerpt: str


class IngestResponse(BaseModel):
    document_id: str
    filename: str
    doc_type: DocType
    chunks: int
    characters: int


class DocumentSummary(BaseModel):
    document_id: str
    filename: str
    doc_type: str
    chunks: int


class DocumentListResponse(BaseModel):
    documents: list[DocumentSummary]


class DeleteResponse(BaseModel):
    document_id: str
    deleted_chunks: int


class ChatTurn(BaseModel):
    """One earlier message, sent by the client so follow-ups make sense."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    doc_type: DocType | None = None
    top_k: int | None = Field(default=None, ge=1, le=12)
    history: list[ChatTurn] = Field(
        default_factory=list,
        max_length=6,
        description="The last few turns, oldest first. Context only, never a source.",
    )


class QueryResponse(BaseModel):
    question: str
    answer: str
    answered_from_documents: bool
    sources: list[SourceCitation]
    input_tokens: int = 0
    output_tokens: int = 0
