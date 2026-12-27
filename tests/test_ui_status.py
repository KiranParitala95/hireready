"""The status screen: health, metrics and the admin key."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from ui.api_client import ApiError

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")

SNAPSHOT = {
    "service": {"version": "0.5.0", "uptime_seconds": 120},
    "requests": {
        "total": 9,
        "by_endpoint": {"POST /api/v1/documents/query": {"2xx": 8, "4xx": 1}},
    },
    "latency_ms": {
        "POST /api/v1/documents/query": {
            "count": 9,
            "avg": 1200.0,
            "p50": 1100.0,
            "p95": 2400.0,
            "max": 2600.0,
        }
    },
    "guardrails": {"injection_refused": 2, "rate_limited": 0},
    "workflow": {"generations": 3, "rewrites": 1, "reviews_failed": 0},
    "tokens": {"writer": {"input": 900, "output": 400}, "total": 1300},
}


class StubClient:
    def __init__(self, metrics_error: ApiError | None = None) -> None:
        self.metrics_error = metrics_error

    def health(self) -> dict:
        return {"status": "ok", "environment": "test", "version": "0.5.0"}

    def list_documents(self) -> list[dict]:
        return []

    def metrics(self) -> dict:
        if self.metrics_error:
            raise self.metrics_error
        return SNAPSHOT

    base_url = "http://127.0.0.1:8000"


def start(monkeypatch, stub: StubClient) -> AppTest:
    from ui import api_client

    monkeypatch.setattr(api_client, "ApiClient", lambda **kwargs: stub)
    monkeypatch.setenv("HIREREADY_API_KEY", "test-key-123")
    monkeypatch.setenv("HIREREADY_ADMIN_KEY", "test-admin-key-999")
    return AppTest.from_file(APP, default_timeout=30).run()


def rendered(result) -> str:
    parts = []
    for name in ("markdown", "caption", "info", "success", "warning", "error", "text"):
        parts += [str(element.value) for element in result.get(name)]
    return " ".join(parts)


def load(result):
    """The tab reads nothing until Refresh is pressed."""
    return next(
        button for button in result.button if button.label == "Refresh"
    ).click().run()


def test_nothing_is_read_until_refresh_is_pressed(monkeypatch):
    result = start(monkeypatch, StubClient())

    assert "Press Refresh" in rendered(result)
    assert "Total requests since start" not in rendered(result)


def test_health_and_totals_are_shown(monkeypatch):
    result = load(start(monkeypatch, StubClient()))

    assert not result.exception
    text = rendered(result)
    assert "Total requests since start: 9" in text
    assert "http://127.0.0.1:8000" in text
    assert any(item.value == "ok" for item in result.metric)


def test_counters_are_listed(monkeypatch):
    result = load(start(monkeypatch, StubClient()))

    text = rendered(result)
    assert "Injection refused: 2" in text
    assert "Generations: 3" in text
    assert "Total tokens: 1300" in text


def test_an_ordinary_key_is_told_to_use_an_admin_key(monkeypatch):
    error = ApiError("This endpoint needs an admin API key", 403, "req-9")
    result = load(start(monkeypatch, StubClient(metrics_error=error)))

    assert not result.exception
    text = rendered(result)
    assert "admin API key" in text
    assert "req-9" in text


def test_the_admin_key_field_is_prefilled_from_the_environment(monkeypatch):
    result = start(monkeypatch, StubClient())

    field = next(item for item in result.text_input if item.label == "Admin key")
    assert field.value == "test-admin-key-999"


def test_a_refresh_button_is_offered(monkeypatch):
    result = start(monkeypatch, StubClient())

    assert any(button.label == "Refresh" for button in result.button)
