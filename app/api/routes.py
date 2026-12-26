import logging
from pathlib import PurePath
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.agents.graph import run_workflow
from app.agents.llm import StructuredModel
from app.agents.models import GenerateRequest, GenerateResponse
from app.api.deps import get_rag_model, get_store, require_admin_key, require_api_key
from app.core import metrics
from app.core.config import settings
from app.core.guardrails import (
    MAX_CHUNKS_PER_DOCUMENT,
    check_injection,
    injection_message,
)
from app.core.logging import request_id_var
from app.rag.answer import answer_question
from app.rag.chunk import chunk_document
from app.rag.extract import EmptyDocument, UnsupportedFileType, extract_text
from app.rag.models import (
    DeleteResponse,
    DocumentListResponse,
    DocType,
    IngestResponse,
    QueryRequest,
    QueryResponse,
)
from app.rag.store import DocumentStore

router = APIRouter()
logger = logging.getLogger("hireready")


def refuse_injection(text: str, source: str) -> None:
    """Rejects text that carries orders aimed at the model. Logs the rule, not the text."""
    found = check_injection(text)
    if found:
        logger.warning("Injection attempt refused in %s", source)
        metrics.record_guardrail("injection_refused")
        raise HTTPException(400, injection_message(found))


@router.get("/", tags=["system"], include_in_schema=False)
def root() -> dict:
    """A plain signpost, so the base address does not look dead in a browser."""
    return {
        "service": "HireReady",
        "version": metrics.VERSION,
        "docs": "/docs",
        "health": "/health",
        "ui": "Run run_ui.bat, then open http://localhost:8501",
    }


@router.get("/health", tags=["system"])
def health() -> dict:
    """Open endpoint, polled by the deployment platform to check the service is alive."""
    # The version makes a stale server obvious, as one was during Phase 6.
    return {
        "status": "ok",
        "environment": settings.environment,
        "version": metrics.VERSION,
    }


@router.get(
    "/api/v1/auth/verify",
    tags=["auth"],
    dependencies=[Depends(require_api_key)],
)
def verify_key() -> dict:
    """Lets a caller confirm its API key is accepted before sending real work."""
    return {"status": "ok", "message": "API key is valid"}


@router.get(
    "/api/v1/metrics",
    tags=["system"],
    dependencies=[Depends(require_admin_key)],
)
def service_metrics() -> dict:
    """Counters for traffic, latency, guardrails, workflow events and tokens.

    Admin only: these are operational figures, not a caller's own data.
    """
    return metrics.snapshot()


@router.post(
    "/api/v1/resume/generate",
    tags=["resume"],
    dependencies=[Depends(require_api_key)],
    response_model=GenerateResponse,
)
async def generate_resume(payload: GenerateRequest) -> GenerateResponse:
    """Runs the four agents and returns the tailored resume with its review."""
    refuse_injection(payload.job_description, "job_description")
    return await run_workflow(payload, request_id=request_id_var.get())


@router.post(
    "/api/v1/documents/ingest",
    tags=["documents"],
    dependencies=[Depends(require_api_key)],
    response_model=IngestResponse,
)
async def ingest_document(
    file: UploadFile = File(..., description="PDF, DOCX, TXT or MD file"),
    doc_type: DocType = Form(..., description="resume or job_description"),
    store: DocumentStore = Depends(get_store),
) -> IngestResponse:
    """Reads an uploaded document, chunks it and stores it for retrieval."""
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File is too large, the limit is {settings.max_upload_mb} MB")

    filename = PurePath(file.filename or "upload").name
    try:
        text = extract_text(filename, data)
    except (UnsupportedFileType, EmptyDocument) as exc:
        raise HTTPException(400, str(exc)) from exc

    refuse_injection(text, "uploaded document")

    chunks = chunk_document(text, doc_type)
    if len(chunks) > MAX_CHUNKS_PER_DOCUMENT:
        metrics.record_guardrail("chunk_cap_refused")
        raise HTTPException(
            400,
            f"Document is too long: it produced {len(chunks)} sections, "
            f"the limit is {MAX_CHUNKS_PER_DOCUMENT}. Please upload a shorter file.",
        )
    document_id = uuid4().hex[:12]
    stored = store.add_document(document_id, filename, doc_type, chunks)
    return IngestResponse(
        document_id=document_id,
        filename=filename,
        doc_type=doc_type,
        chunks=stored,
        characters=len(text),
    )


@router.get(
    "/api/v1/documents",
    tags=["documents"],
    dependencies=[Depends(require_api_key)],
    response_model=DocumentListResponse,
)
def list_documents(
    store: DocumentStore = Depends(get_store),
) -> DocumentListResponse:
    """Lists the stored documents and how many chunks each holds."""
    return DocumentListResponse(documents=store.list_documents())


@router.delete(
    "/api/v1/documents/{document_id}",
    tags=["documents"],
    dependencies=[Depends(require_api_key)],
    response_model=DeleteResponse,
)
def delete_document(
    document_id: str, store: DocumentStore = Depends(get_store)
) -> DeleteResponse:
    """Removes one document and all of its chunks."""
    deleted = store.delete_document(document_id)
    if deleted == 0:
        raise HTTPException(404, "Document not found")
    return DeleteResponse(document_id=document_id, deleted_chunks=deleted)


@router.post(
    "/api/v1/documents/query",
    tags=["documents"],
    dependencies=[Depends(require_api_key)],
    response_model=QueryResponse,
)
async def query_documents(
    payload: QueryRequest,
    store: DocumentStore = Depends(get_store),
    model: StructuredModel = Depends(get_rag_model),
) -> QueryResponse:
    """Answers a question from the stored documents and cites its sources."""
    refuse_injection(payload.question, "question")
    # The history is sent by the client, so it is user text like any other.
    for turn in payload.history:
        refuse_injection(turn.content, "conversation history")
    return await answer_question(payload, store, model)
