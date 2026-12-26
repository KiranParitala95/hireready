import logging
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.agents.llm import (
    ModelBusyError,
    ModelOutputError,
    ModelUnavailableError,
    WorkflowTimeoutError,
)
from app.api.routes import router
from app.core.config import settings
from app.core import metrics
from app.core.logging import request_id_var, setup_logging
from app.core.rate_limit import limiter
from app.rag.store import StoreUnavailableError

setup_logging(settings.log_level)
logger = logging.getLogger("hireready")

# Our own limit, reported as JSON by the middleware below. FastAPI's hard limit
# sits above it and catches a body that arrives without a Content-Length header.
MAX_BODY_BYTES = 256 * 1024
MAX_UPLOAD_BYTES = settings.max_upload_mb * 1024 * 1024
HARD_BODY_LIMIT = MAX_UPLOAD_BYTES + 1024 * 1024

app = FastAPI(
    title="HireReady",
    version=metrics.VERSION,
    description="Multi-agent resume generation system with ATS optimisation.",
    max_body_size=HARD_BODY_LIMIT,
)
app.include_router(router)


RESUME_PATH_PREFIX = "/api/v1/resume/"
INGEST_PATH = "/api/v1/documents/ingest"
QUERY_PATH = "/api/v1/documents/query"


def client_address(request: Request) -> str:
    """The caller's address, read from the proxy header only when configured."""
    if settings.trust_proxy_header:
        forwarded = request.headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


def within_rate_limit(request: Request) -> bool:
    """Applies the general API limit, or the tighter one for model-backed calls."""
    path = request.url.path
    if not path.startswith("/api/"):
        return True
    client = client_address(request)
    if path.startswith(RESUME_PATH_PREFIX) or path == QUERY_PATH:
        return limiter.allow(f"{client}|model", settings.resume_rate_limit_per_minute)
    return limiter.allow(f"{client}|api")


def endpoint_label(request: Request) -> str:
    """Method plus the route pattern, so one document id does not become a metric."""
    route = request.scope.get("route")
    path = getattr(route, "path", None) or "unmatched"
    return f"{request.method} {path}"


def error_response(status_code: int, message: str, **extra) -> JSONResponse:
    content = {"error": message, "request_id": request_id_var.get()}
    content.update(extra)
    return JSONResponse(
        status_code=status_code,
        content=content,
        headers={"X-Request-ID": request_id_var.get()},
    )


@app.middleware("http")
async def add_request_context(request: Request, call_next):
    """Tags every request with an id, applies the rate limit, logs the outcome.

    The limit is checked here, before routing, so that a flood of requests with
    invalid keys is stopped as well.
    """
    request_id = uuid.uuid4().hex[:8]
    request_id_var.set(request_id)
    started = time.perf_counter()

    if not within_rate_limit(request):
        logger.warning("Rate limit hit on %s", request.url.path)
        metrics.record_guardrail("rate_limited")
        return error_response(429, "Rate limit exceeded, please try again later")

    is_upload = request.url.path == INGEST_PATH
    allowed_bytes = MAX_UPLOAD_BYTES if is_upload else MAX_BODY_BYTES
    declared_size = request.headers.get("content-length", "")
    if declared_size.isdigit() and int(declared_size) > allowed_bytes:
        logger.warning("Body of %s bytes refused on %s", declared_size, request.url.path)
        metrics.record_guardrail("body_too_large")
        message = (
            f"File is too large, the limit is {settings.max_upload_mb} MB"
            if is_upload
            else "Request is too large, please shorten the profile"
        )
        return error_response(413, message)

    response = await call_next(request)
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    metrics.record_request(endpoint_label(request), response.status_code, duration_ms)
    logger.info(
        "%s %s -> %s in %sms",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(HTTPException)
@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    """Covers Starlette's own 404 and 405 too, so every error has one shape."""
    return error_response(exc.status_code, exc.detail)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Reports which fields are wrong, never the values that were sent.

    FastAPI's default body echoes the request back, which would return the
    candidate's name, email and phone inside an error.
    """
    fields = [
        {"field": ".".join(str(part) for part in error["loc"]), "problem": error["msg"]}
        for error in exc.errors()
    ]
    return error_response(422, "Invalid request body", fields=fields)


@app.exception_handler(ModelOutputError)
async def handle_model_output(request: Request, exc: ModelOutputError) -> JSONResponse:
    logger.error("Model output rejected: %s", exc)
    return error_response(502, "The AI model returned an unusable response")


@app.exception_handler(ModelBusyError)
async def handle_model_busy(request: Request, exc: ModelBusyError) -> JSONResponse:
    logger.warning("Upstream model busy: %s", exc)
    return error_response(503, "Server is busy currently, please try again later")


@app.exception_handler(ModelUnavailableError)
async def handle_model_unavailable(
    request: Request, exc: ModelUnavailableError
) -> JSONResponse:
    logger.error("Upstream model failed: %s", exc)
    return error_response(502, "The AI service could not complete this request")


@app.exception_handler(WorkflowTimeoutError)
async def handle_workflow_timeout(
    request: Request, exc: WorkflowTimeoutError
) -> JSONResponse:
    logger.warning("Workflow timed out: %s", exc)
    metrics.record_guardrail("workflow_timeout")
    return error_response(504, "The request took too long, please try again")


@app.exception_handler(StoreUnavailableError)
async def handle_store_unavailable(
    request: Request, exc: StoreUnavailableError
) -> JSONResponse:
    logger.error("Document store unavailable: %s", exc)
    return error_response(
        503, "Document service is unavailable, please try again later"
    )


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error")
    return error_response(500, "Internal server error")
