from fastapi import APIRouter, Depends

from app.agents.graph import run_workflow
from app.agents.models import GenerateRequest, GenerateResponse
from app.api.deps import require_api_key
from app.core.config import settings
from app.core.logging import request_id_var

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


@router.post(
    "/api/v1/resume/generate",
    tags=["resume"],
    dependencies=[Depends(require_api_key)],
    response_model=GenerateResponse,
)
async def generate_resume(payload: GenerateRequest) -> GenerateResponse:
    """Runs the four agents and returns the tailored resume with its review."""
    return await run_workflow(payload, request_id=request_id_var.get())
