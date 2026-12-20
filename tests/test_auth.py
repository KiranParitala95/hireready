import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.rate_limit import RATE_LIMIT_PER_MINUTE
from app.core.rate_limit import RATE_LIMIT_PER_MINUTE, limiter
from app.main import app

client = TestClient(app)
VERIFY_URL = "/api/v1/auth/verify"
TEST_KEY = "test-key-123"


@pytest.fixture(autouse=True)
def api_keys_configured(monkeypatch):
    monkeypatch.setattr(settings, "api_keys", TEST_KEY)
    limiter.reset()


def test_health_needs_no_key():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_verify_without_key_is_rejected():
    response = client.get(VERIFY_URL)
    assert response.status_code == 401
    assert response.json()["error"] == "Invalid or missing API key"


def test_verify_with_wrong_key_is_rejected():
    response = client.get(VERIFY_URL, headers={"X-API-Key": "wrong-key"})
    assert response.status_code == 401


def test_verify_with_non_ascii_key_is_rejected_not_crashed():
    # Sent as bytes, because a real client may put any byte in a header.
    response = client.get(VERIFY_URL, headers={"X-API-Key": "ké y".encode("utf-8")})
    assert response.status_code == 401
    assert response.json()["error"] == "Invalid or missing API key"


def test_verify_with_correct_key_succeeds():
    response = client.get(VERIFY_URL, headers={"X-API-Key": TEST_KEY})
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_every_response_carries_a_request_id():
    response = client.get("/health")
    assert len(response.headers["X-Request-ID"]) == 8


def test_rate_limit_blocks_excess_requests():
    headers = {"X-API-Key": TEST_KEY}
    statuses = [
        client.get(VERIFY_URL, headers=headers).status_code
        for _ in range(RATE_LIMIT_PER_MINUTE + 5)
    ]
    assert statuses.count(200) == RATE_LIMIT_PER_MINUTE
    assert statuses[-1] == 429


def test_rate_limit_also_blocks_invalid_keys():
    headers = {"X-API-Key": "wrong-key"}
    statuses = [
        client.get(VERIFY_URL, headers=headers).status_code
        for _ in range(RATE_LIMIT_PER_MINUTE + 5)
    ]
    assert statuses.count(401) == RATE_LIMIT_PER_MINUTE
    assert statuses[-1] == 429


def test_health_is_not_rate_limited():
    statuses = [
        client.get("/health").status_code for _ in range(RATE_LIMIT_PER_MINUTE + 5)
    ]
    assert set(statuses) == {200}


def test_rate_limit_window_resets():
    assert limiter.allow("client-a", now=0.0) is True
    for _ in range(RATE_LIMIT_PER_MINUTE):
        limiter.allow("client-a", now=0.0)
    assert limiter.allow("client-a", now=0.0) is False
    assert limiter.allow("client-a", now=61.0) is True


def test_forwarded_header_is_ignored_by_default():
    """Without a proxy, a caller must not escape the limit by faking the header."""
    headers = {"X-API-Key": "wrong-key"}
    statuses = []
    for n in range(RATE_LIMIT_PER_MINUTE + 2):
        spoofed = {**headers, "X-Forwarded-For": f"10.0.0.{n}"}
        statuses.append(client.get(VERIFY_URL, headers=spoofed).status_code)

    assert statuses[-1] == 429


def test_forwarded_header_separates_clients_when_trusted(monkeypatch):
    monkeypatch.setattr(settings, "trust_proxy_header", True)
    headers = {"X-API-Key": TEST_KEY}

    first = [
        client.get(
            VERIFY_URL, headers={**headers, "X-Forwarded-For": "203.0.113.1"}
        ).status_code
        for _ in range(RATE_LIMIT_PER_MINUTE + 1)
    ]
    second = client.get(
        VERIFY_URL, headers={**headers, "X-Forwarded-For": "203.0.113.2"}
    )

    assert first[-1] == 429
    assert second.status_code == 200


def test_first_address_in_the_chain_is_used(monkeypatch):
    monkeypatch.setattr(settings, "trust_proxy_header", True)
    chain = {"X-API-Key": TEST_KEY, "X-Forwarded-For": "203.0.113.7, 70.41.3.18"}

    for _ in range(RATE_LIMIT_PER_MINUTE):
        client.get(VERIFY_URL, headers=chain)
    blocked = client.get(VERIFY_URL, headers=chain)
    other = client.get(
        VERIFY_URL, headers={"X-API-Key": TEST_KEY, "X-Forwarded-For": "70.41.3.18"}
    )

    assert blocked.status_code == 429
    assert other.status_code == 200


def test_unconfigured_keys_return_503(monkeypatch):
    monkeypatch.setattr(settings, "api_keys", "")
    response = client.get(VERIFY_URL, headers={"X-API-Key": TEST_KEY})

    assert response.status_code == 503
    assert response.json()["error"] == "API keys are not configured"


def test_error_body_hides_internals():
    response = client.get(VERIFY_URL)
    assert set(response.json()) == {"error", "request_id"}
