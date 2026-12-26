from functools import lru_cache
from secrets import compare_digest

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.agents.llm import StructuredModel
from app.core.config import settings
from app.rag.store import DocumentStore, StoreUnavailableError, default_store

# auto_error=False so that a missing header reaches our own handler
# and returns the same JSON error shape as a wrong key.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def matches(api_key: str | None, allowed: list[str]) -> bool:
    # Compared as bytes: compare_digest refuses strings holding non-ASCII
    # characters, and a header carrying one must give 401, not a server error.
    supplied = (api_key or "").encode("utf-8")
    return any(compare_digest(supplied, key.encode("utf-8")) for key in allowed)


def require_api_key(api_key: str | None = Security(api_key_header)) -> str:
    """Rejects any request whose X-API-Key header is missing or unknown."""
    allowed = settings.api_key_list
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API keys are not configured",
        )
    if not matches(api_key, allowed):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )
    return api_key


def require_admin_key(api_key: str | None = Security(api_key_header)) -> str:
    """Operational data needs its own key, not an ordinary caller's key."""
    allowed = settings.admin_key_list
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin access is not configured",
        )
    if not matches(api_key, allowed):
        # 403, not 401: an ordinary key is valid, it is simply not enough here.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint needs an admin API key",
        )
    return api_key


@lru_cache(maxsize=1)
def _rag_model() -> StructuredModel:
    return StructuredModel("rag")


def get_store() -> DocumentStore:
    """The vector store. Overridden in tests with a temporary one."""
    try:
        return default_store()
    except Exception as exc:
        # An unwritable folder or a broken install must not look like a bug.
        raise StoreUnavailableError(f"store could not be opened: {exc}") from exc


def get_rag_model() -> StructuredModel:
    """The model that answers document questions. Overridden in tests."""
    return _rag_model()
