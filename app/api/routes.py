from fastapi import APIRouter, Depends

from app.api.deps import require_api_key
from app.core.config import settings

router = APIRouter()


@router.get("/health", tags=["system"])
def health() -> dict:
    """Open endpoint, polled by the deployment platform to check the service is alive."""
    return {"status": "ok", "environment": settings.environment}


@router.get(
    "/api/v1/auth/verify",
    tags=["auth"],
    dependencies=[Depends(require_api_key)],
)
def verify_key() -> dict:
    """Lets a caller confirm its API key is accepted before sending real work."""
    return {"status": "ok", "message": "API key is valid"}
