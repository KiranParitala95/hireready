"""The resume screen, driven by Streamlit's own AppTest. No browser, no server."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ui.api_client import ApiError

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")


class StubClient:
    """Stands in for ApiClient. Records calls and returns prepared answers."""

    def __init__(self, result=None, error: ApiError | None = None) -> None:
        self.result = result or sample_result()
        self.error = error
        self.calls: list[tuple] = []

    base_url = "http://127.0.0.1:8000"

    def health(self) -> dict:
        return {"status": "ok", "environment": "test"}

    def metrics(self) -> dict:
        return {}

    def list_documents(self) -> list[dict]:
        # Every tab renders on each run, so the documents screen needs this too.
        return []

    def generate_resume(self, profile, job_description) -> dict:
        self.calls.append((profile, job_description))
        if self.error:
            raise self.error
        return self.result


def sample_result() -> dict:
    return {
        "resume": {
            "professional_summary": "Backend engineer with two years of experience.",
            "experience_bullets": ["Built REST APIs serving 12 endpoints."],
            "skills_section": ["Python", "FastAPI"],
            "project_descriptions": ["HireReady, a multi-agent resume tool."],
        },
        "ats": {
            "ats_score": 72,
            "matched_keywords": ["Python"],
            "missing_keywords": ["Kubernetes"],
            "formatting_suggestions": ["use a single-column layout"],
            "role_alignment": "Strong language match.",
        },
        "review": {
            "professionalism_score": 9,
            "hard_failures": [],
            "suggestions": [],
            "is_acceptable": True,
        },
        "review_passed": True,
        "rewrite_count": 0,
        "grounding_findings": [],
        "warnings": [],
        "timings_ms": {"analyzer": 1200.0, "writer": 3400.0},
        "usage": {
            "analyzer": {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
            "writer": {"input_tokens": 300, "output_tokens": 180, "total_tokens": 480},
        },
        "request_id": "req-abc123",
    }


@pytest.fixture
def app(monkeypatch):
    """Runs the real app file with the API client replaced by a stub."""
    stub = StubClient()
    monkeypatch.setattr(api_client_module(), "ApiClient", lambda **kwargs: stub)
    monkeypatch.setenv("HIREREADY_API_KEY", "test-key-123")
    test = AppTest.from_file(APP, default_timeout=30)
    test.stub = stub
    return test


def api_client_module():
    from ui import api_client

    return api_client


def text_of(app_result) -> str:
    """Everything the app rendered, as one string, for simple assertions."""
    parts = []
    for element in app_result.get("markdown") + app_result.get("caption"):
        parts.append(element.value)
    for element in app_result.get("warning") + app_result.get("error"):
        parts.append(element.value)
    for element in app_result.get("success") + app_result.get("info"):
        parts.append(element.value)
    return " ".join(str(part) for part in parts)


def test_app_starts_with_four_tabs(app):
    result = app.run()

    assert not result.exception
    assert len(result.tabs) == 4


def test_validation_blocks_an_empty_form_without_calling_the_api(app):
    result = app.run()
    result.button(key="FormSubmitter:profile_form-Generate resume").click().run()

    assert app.stub.calls == []
    assert "Name is required." in text_of(result)
    assert "Add at least one skill" in text_of(result)


def test_sample_profile_fills_the_form(app):
    result = app.run()
    result.button[0].click().run()

    assert "Kiran Paritala" in result.text_input(key="name").value
    assert "FastAPI" in result.text_area(key="skills").value


def test_successful_generation_renders_the_resume(app):
    result = app.run()
    result.button[0].click().run()  # load the sample profile
    result.button(key="FormSubmitter:profile_form-Generate resume").click().run()

    rendered = text_of(result)
    assert len(app.stub.calls) == 1
    assert "Professional summary" in rendered
    assert "Review passed" in rendered
    assert "req-abc123" in rendered
    # The scores are drawn as our own cards, not Streamlit metrics.
    assert "72 / 100" in rendered


def test_api_error_is_shown_without_crashing(monkeypatch):
    stub = StubClient(
        error=ApiError("Server is busy currently, please try again later.", 503, "req-9")
    )
    monkeypatch.setattr(api_client_module(), "ApiClient", lambda **kwargs: stub)
    monkeypatch.setenv("HIREREADY_API_KEY", "test-key-123")
    test = AppTest.from_file(APP, default_timeout=30)

    result = test.run()
    result.button[0].click().run()
    result.button(key="FormSubmitter:profile_form-Generate resume").click().run()

    assert not result.exception
    rendered = text_of(result)
    assert "Server is busy currently" in rendered
    assert "req-9" in rendered
