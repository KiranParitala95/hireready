from fastapi import FastAPI

from app.core.config import settings

app = FastAPI(
    title="Enterprise AI Resume Generator",
    version="0.1.0",
    description="Multi-agent resume generation system with ATS optimisation.",
)


@app.get("/health", tags=["system"])
def health() -> dict:
    return {"status": "ok", "environment": settings.environment}
