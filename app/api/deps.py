from secrets import compare_digest

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import settings

# auto_error=False so that a missing header reaches our own handler
# and returns the same JSON error shape as a wrong key.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(api_key: str | None = Security(api_key_header)) -> str:
    """Rejects any request whose X-API-Key header is missing or unknown."""
    allowed = settings.api_key_list
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API keys are not configured",
        )
    # Compared as bytes: compare_digest refuses strings holding non-ASCII
    # characters, and a header carrying one must give 401, not a server error.
    supplied = (api_key or "").encode("utf-8")
    if not any(compare_digest(supplied, key.encode("utf-8")) for key in allowed):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )
    return api_key
