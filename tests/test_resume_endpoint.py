"""The generate endpoint: authentication, validation and its own rate limit.

The workflow itself is replaced, so no agent and no model is involved here.
"""

from fastapi.testclient import TestClient

from app.agents.models import GenerateResponse
from app.core.config import settings
from app.main import app
from tests.conftest import (
    TEST_API_KEY,
    sample_analysis,
    sample_ats,
    sample_job_description,
    sample_profile,
    sample_resume,
    sample_review,
)

client = TestClient(app)
URL = "/api/v1/resume/generate"
HEADERS = {"X-API-Key": TEST_API_KEY}


def valid_body() -> dict:
    return {
        "profile": sample_profile().model_dump(),
        "job_description": sample_job_description(),
    }


def fake_response() -> GenerateResponse:
    return GenerateResponse(
        analysis=sample_analysis(),
        ats=sample_ats(),
        resume=sample_resume(),
        review=sample_review(),
        review_passed=True,
        rewrite_count=0,
        warnings=[],
        timings_ms={"analyzer": 1.0},
        usage={},
        request_id="req-1234",
    )


def patch_workflow(monkeypatch):
    async def fake_run(payload, request_id, models=None):
        return fake_response()

    monkeypatch.setattr("app.api.routes.run_workflow", fake_run)


def test_generate_requires_an_api_key():
    response = client.post(URL, json=valid_body())
    assert response.status_code == 401


def test_generate_returns_the_structured_result(monkeypatch):
    patch_workflow(monkeypatch)
    response = client.post(URL, json=valid_body(), headers=HEADERS)

    assert response.status_code == 200
    body = response.json()
    assert body["review_passed"] is True
    assert body["ats"]["ats_score"] == 72
    assert "professional_summary" in body["resume"]


def test_short_job_description_is_rejected(monkeypatch):
    patch_workflow(monkeypatch)
    body = valid_body()
    body["job_description"] = "too short"
    response = client.post(URL, json=body, headers=HEADERS)

    assert response.status_code == 422


def test_missing_profile_is_rejected(monkeypatch):
    patch_workflow(monkeypatch)
    response = client.post(
        URL, json={"job_description": sample_job_description()}, headers=HEADERS
    )

    assert response.status_code == 422


def test_generate_has_its_own_tighter_rate_limit(monkeypatch):
    patch_workflow(monkeypatch)
    limit = settings.resume_rate_limit_per_minute
    statuses = [
        client.post(URL, json=valid_body(), headers=HEADERS).status_code
        for _ in range(limit + 2)
    ]

    assert statuses.count(200) == limit
    assert statuses[-1] == 429


def test_generate_limit_does_not_block_other_endpoints(monkeypatch):
    patch_workflow(monkeypatch)
    for _ in range(settings.resume_rate_limit_per_minute + 2):
        client.post(URL, json=valid_body(), headers=HEADERS)

    assert client.get("/api/v1/auth/verify", headers=HEADERS).status_code == 200
    assert client.get("/health").status_code == 200
