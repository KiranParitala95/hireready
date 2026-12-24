"""Personal data must not reach the model prompts or the logs."""

import asyncio
import logging

from fastapi.testclient import TestClient

from app.agents.llm import ModelUnavailableError
from app.agents.profile_analyzer import analyze_profile
from app.core.logging import JsonFormatter, redact
from app.main import app
from tests.conftest import (
    TEST_API_KEY,
    FakeModel,
    sample_analysis,
    sample_job_description,
    sample_profile,
)

HEADERS = {"X-API-Key": TEST_API_KEY}
CONTACT = ("Kiran Paritala", "kiran@example.com", "9999999999")


def formatted(record: logging.LogRecord) -> str:
    return JsonFormatter().format(record)


def test_redaction_masks_contact_and_identity_numbers():
    text = (
        "kiran@example.com called from +91 99999 99999, "
        "Aadhaar 123456789012, PAN ABCDE1234F"
    )

    cleaned = redact(text)

    assert "[email]" in cleaned
    assert "[phone]" in cleaned
    assert "[id-number]" in cleaned
    assert "kiran@example.com" not in cleaned
    assert "ABCDE1234F" not in cleaned


def test_redaction_leaves_ordinary_log_text_alone():
    text = "POST /api/v1/resume/generate -> 200 in 2431.78ms request 4f2a9c11"

    assert redact(text) == text


# Layer 1: minimisation, the contact fields never enter a prompt.


def test_profile_for_model_drops_contact_fields():
    serialised = sample_profile().for_model()

    for value in CONTACT:
        assert value not in serialised
    assert "FastAPI" in serialised


def test_agent_prompt_carries_no_contact_details():
    model = FakeModel(sample_analysis())

    asyncio.run(analyze_profile(sample_profile(), model))

    _, user_prompt = model.calls[0]
    for value in CONTACT:
        assert value not in user_prompt


# Layer 2: redaction, nothing personal survives into a log line.


def test_upstream_error_quoting_the_prompt_is_redacted(monkeypatch, caplog):
    async def failed(payload, request_id, models=None):
        raise ModelUnavailableError(
            "writer: Groq rejected the request. Prompt was: "
            "kiran@example.com, phone 9999999999"
        )

    monkeypatch.setattr("app.api.routes.run_workflow", failed)
    client = TestClient(app)

    with caplog.at_level(logging.WARNING):
        response = client.post(
            "/api/v1/resume/generate",
            headers=HEADERS,
            json={
                "profile": sample_profile().model_dump(),
                "job_description": sample_job_description(),
            },
        )

    output = " ".join(formatted(record) for record in caplog.records)
    assert response.status_code == 502
    assert "kiran@example.com" not in output
    assert "9999999999" not in output
    assert "[email]" in output


def test_traceback_with_personal_data_is_redacted(caplog):
    logger = logging.getLogger("hireready.test")

    with caplog.at_level(logging.ERROR):
        try:
            raise ValueError("profile of kiran@example.com, phone 9999999999")
        except ValueError:
            logger.exception("Unhandled error")

    output = " ".join(formatted(record) for record in caplog.records)
    assert "kiran@example.com" not in output
    assert "9999999999" not in output
    assert "[email]" in output
