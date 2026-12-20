"""The generate endpoint: authentication, validation and its own rate limit.

The workflow itself is replaced, so no agent and no model is involved here.
"""

from fastapi.testclient import TestClient

from app.agents.llm import ModelBusyError, ModelOutputError, ModelUnavailableError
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


def test_validation_error_uses_our_error_shape(monkeypatch):
    patch_workflow(monkeypatch)
    body = valid_body()
    body["job_description"] = "too short"
    response = client.post(URL, json=body, headers=HEADERS)

    assert response.status_code == 422
    payload = response.json()
    assert set(payload) == {"error", "request_id", "fields"}
    assert payload["fields"][0]["field"] == "body.job_description"
    assert "at least 50" in payload["fields"][0]["problem"]


def test_validation_error_does_not_echo_personal_data(monkeypatch):
    patch_workflow(monkeypatch)
    body = valid_body()
    body["job_description"] = "too short"
    response = client.post(URL, json=body, headers=HEADERS)

    text = response.text
    assert "kiran@example.com" not in text
    assert "Kiran Paritala" not in text
    assert "9999999999" not in text


def test_overlong_skill_is_rejected(monkeypatch):
    patch_workflow(monkeypatch)
    body = valid_body()
    body["profile"]["skills"] = ["x" * 201]
    response = client.post(URL, json=body, headers=HEADERS)

    assert response.status_code == 422
    assert response.json()["fields"][0]["field"] == "body.profile.skills.0"


def test_hundred_skills_are_accepted(monkeypatch):
    patch_workflow(monkeypatch)
    body = valid_body()
    body["profile"]["skills"] = [f"skill {i}" for i in range(100)]
    response = client.post(URL, json=body, headers=HEADERS)

    assert response.status_code == 200


def test_more_than_hundred_skills_are_rejected(monkeypatch):
    patch_workflow(monkeypatch)
    body = valid_body()
    body["profile"]["skills"] = [f"skill {i}" for i in range(101)]
    response = client.post(URL, json=body, headers=HEADERS)

    assert response.status_code == 422
    assert "at most 100" in response.json()["fields"][0]["problem"]


def test_oversized_body_is_rejected(monkeypatch):
    patch_workflow(monkeypatch)
    body = valid_body()
    body["padding"] = "z" * 300_000
    response = client.post(URL, json=body, headers=HEADERS)

    assert response.status_code == 413
    payload = response.json()
    assert payload["error"] == "Request is too large, please shorten the profile"
    assert "request_id" in payload


def test_groq_rate_limit_returns_busy_message(monkeypatch):
    async def busy(payload, request_id, models=None):
        raise ModelBusyError("analyzer: Groq is rate limited (429)")

    monkeypatch.setattr("app.api.routes.run_workflow", busy)
    response = client.post(URL, json=valid_body(), headers=HEADERS)

    assert response.status_code == 503
    assert response.json()["error"] == "Server is busy currently, please try again later"
    assert "429" not in response.text


def test_groq_failure_returns_502_without_internal_detail(monkeypatch):
    async def failed(payload, request_id, models=None):
        raise ModelUnavailableError("writer: Groq rejected the request (400 bad schema)")

    monkeypatch.setattr("app.api.routes.run_workflow", failed)
    response = client.post(URL, json=valid_body(), headers=HEADERS)

    assert response.status_code == 502
    assert response.json()["error"] == "The AI service could not complete this request"
    assert "bad schema" not in response.text


def test_unexpected_error_returns_a_clean_500(monkeypatch):
    async def explode(payload, request_id, models=None):
        raise ZeroDivisionError("secret internal detail")

    monkeypatch.setattr("app.api.routes.run_workflow", explode)
    quiet_client = TestClient(app, raise_server_exceptions=False)
    response = quiet_client.post(URL, json=valid_body(), headers=HEADERS)

    assert response.status_code == 500
    assert response.json()["error"] == "Internal server error"
    assert "secret internal detail" not in response.text


def test_unusable_model_output_returns_502(monkeypatch):
    async def unusable(payload, request_id, models=None):
        raise ModelOutputError("reviewer returned output that did not match its schema")

    monkeypatch.setattr("app.api.routes.run_workflow", unusable)
    response = client.post(URL, json=valid_body(), headers=HEADERS)

    assert response.status_code == 502
    assert response.json()["error"] == "The AI model returned an unusable response"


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
