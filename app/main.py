import logging
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.agents.llm import ModelOutputError
from app.api.routes import router
from app.core.config import settings
from app.core.logging import request_id_var, setup_logging
from app.core.rate_limit import limiter

setup_logging(settings.log_level)
logger = logging.getLogger("hireready")

app = FastAPI(
    title="HireReady",
    version="0.2.0",
    description="Multi-agent resume generation system with ATS optimisation.",
)
app.include_router(router)


RESUME_PATH_PREFIX = "/api/v1/resume/"


def within_rate_limit(request: Request) -> bool:
    """Applies the general API limit, or the tighter one for resume generation."""
    path = request.url.path
    if not path.startswith("/api/"):
        return True
    client = request.client.host if request.client else "unknown"
    if path.startswith(RESUME_PATH_PREFIX):
        return limiter.allow(
            f"{client}|resume", settings.resume_rate_limit_per_minute
        )
    return limiter.allow(f"{client}|api")


def error_response(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": message, "request_id": request_id_var.get()},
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
        return error_response(429, "Rate limit exceeded, please try again later")

    response = await call_next(request)
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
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
async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    return error_response(exc.status_code, exc.detail)


@app.exception_handler(ModelOutputError)
async def handle_model_output(request: Request, exc: ModelOutputError) -> JSONResponse:
    logger.error("Model output rejected: %s", exc)
    return error_response(502, "The AI model returned an unusable response")


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error")
    return error_response(500, "Internal server error")
