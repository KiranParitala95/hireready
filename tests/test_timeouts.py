"""Time limits on model calls and on the whole workflow, and store failures."""

import asyncio

import groq
import httpx
from fastapi.testclient import TestClient

from app.agents.graph import run_workflow
from app.agents.llm import AgentModels, ModelBusyError, StructuredModel
from app.agents.models import GenerateRequest
from app.core.config import settings
from app.main import app
from tests.conftest import (
    TEST_API_KEY,
    FakeModel,
    sample_analysis,
    sample_ats,
    sample_job_description,
    sample_profile,
    sample_resume,
    sample_review,
)
from tests.test_llm import StubLLM, StubRunnable

HEADERS = {"X-API-Key": TEST_API_KEY}
client = TestClient(app)


def valid_body() -> dict:
    return {
        "profile": sample_profile().model_dump(),
        "job_description": sample_job_description(),
    }


def test_model_client_uses_the_configured_timeout_and_retry_limit(monkeypatch):
    monkeypatch.setattr(settings, "groq_timeout_seconds", 17)

    model = StructuredModel("analyzer")

    assert model._llm.request_timeout == 17
    assert model._llm.max_retries == 1


def test_a_groq_timeout_becomes_a_busy_error():
    model = StructuredModel("analyzer")
    runnable = StubRunnable(
        groq.APITimeoutError(request=httpx.Request("POST", "https://api.groq.com"))
    )
    model._llm = StubLLM(runnable)

    try:
        asyncio.run(model.call(type(sample_analysis()), "system", "user"))
    except ModelBusyError as error:
        assert "analyzer" in str(error)
    else:
        raise AssertionError("a timeout must raise ModelBusyError")


def test_endpoint_returns_503_when_a_call_times_out(monkeypatch):
    async def timed_out(payload, request_id, models=None):
        raise ModelBusyError("writer: Groq is unavailable or rate limited (timeout)")

    monkeypatch.setattr("app.api.routes.run_workflow", timed_out)
    response = client.post("/api/v1/resume/generate", headers=HEADERS, json=valid_body())

    assert response.status_code == 503
    assert response.json()["error"] == "Server is busy currently, please try again later"


class SlowModel(FakeModel):
    """A fake agent that takes longer than the workflow budget."""

    async def call(self, schema, system_prompt, user_prompt):
        await asyncio.sleep(0.5)
        return await super().call(schema, system_prompt, user_prompt)


def test_workflow_over_its_budget_returns_504(monkeypatch):
    monkeypatch.setattr(settings, "workflow_timeout_seconds", 0.05)
    models = AgentModels(
        analyzer=SlowModel(sample_analysis()),
        ats=FakeModel(sample_ats()),
        writer=FakeModel(sample_resume()),
        reviewer=FakeModel(sample_review(score=9)),
    )

    async def slow_workflow(payload, request_id, models_arg=None):
        return await run_workflow(payload, request_id, models=models)

    monkeypatch.setattr("app.api.routes.run_workflow", slow_workflow)
    response = client.post("/api/v1/resume/generate", headers=HEADERS, json=valid_body())

    assert response.status_code == 504
    assert response.json()["error"] == "The request took too long, please try again"


def test_workflow_finishing_in_time_is_unaffected():
    models = AgentModels(
        analyzer=FakeModel(sample_analysis()),
        ats=FakeModel(sample_ats()),
        writer=FakeModel(sample_resume()),
        reviewer=FakeModel(sample_review(score=9)),
    )
    request = GenerateRequest(
        profile=sample_profile(), job_description=sample_job_description()
    )

    response = asyncio.run(run_workflow(request, "req-1234", models=models))

    assert response.review_passed is True


def test_store_failure_returns_503(rag_store, monkeypatch):
    from app.api.deps import get_store

    def broken(*args, **kwargs):
        raise RuntimeError("chroma disk is gone")

    monkeypatch.setattr(rag_store.collection, "get", broken)
    app.dependency_overrides[get_store] = lambda: rag_store
    try:
        response = client.get("/api/v1/documents", headers=HEADERS)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["error"] == (
        "Document service is unavailable, please try again later"
    )
