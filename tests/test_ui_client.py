"""The UI's API client: headers, timeouts and readable errors."""

import httpx
import pytest

from ui.api_client import (
    DEFAULT_TIMEOUT,
    GENERATE_TIMEOUT,
    ApiClient,
    ApiError,
)

BASE_URL = "http://testapi:8000"


def client_with(handler, api_key: str = "test-key-123") -> ApiClient:
    return ApiClient(
        base_url=BASE_URL, api_key=api_key, transport=httpx.MockTransport(handler)
    )


def json_response(status_code: int, payload: dict) -> httpx.Response:
    return httpx.Response(status_code, json=payload)


def test_successful_call_sends_the_api_key_and_returns_json():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers.get("x-api-key")
        seen["url"] = str(request.url)
        return json_response(200, {"status": "ok", "environment": "test"})

    result = client_with(handler).metrics()

    assert result["status"] == "ok"
    assert seen["key"] == "test-key-123"
    assert seen["url"] == f"{BASE_URL}/api/v1/metrics"


def test_health_is_called_without_the_key():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "x-api-key" not in request.headers
        return json_response(200, {"status": "ok"})

    assert client_with(handler, api_key="").health()["status"] == "ok"


def test_missing_key_is_reported_before_any_request():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request should be sent without a key")

    with pytest.raises(ApiError) as error:
        client_with(handler, api_key="").list_documents()

    assert "No API key set" in str(error.value)


def test_401_tells_the_user_where_to_fix_the_key():
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            401, {"error": "Invalid or missing API key", "request_id": "abc123"}
        )

    with pytest.raises(ApiError) as error:
        client_with(handler).list_documents()

    assert str(error.value) == "API key is missing or wrong. Check the sidebar."
    assert error.value.request_id == "abc123"


def test_guardrail_message_is_passed_through_unchanged():
    message = 'Suspicious instruction text found: "ignore previous instructions".'

    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(400, {"error": message, "request_id": "req-9"})

    with pytest.raises(ApiError) as error:
        client_with(handler).query("anything")

    assert str(error.value) == message
    assert error.value.status_code == 400


def test_validation_fields_are_added_to_the_message():
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            422,
            {
                "error": "Invalid request body",
                "request_id": "req-1",
                "fields": [
                    {"field": "profile.skills", "problem": "List should have at least 1 item"}
                ],
            },
        )

    with pytest.raises(ApiError) as error:
        client_with(handler).generate_resume({}, "job")

    assert "Invalid request body" in str(error.value)
    assert "profile.skills" in str(error.value)


def test_unreachable_server_is_explained_plainly():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(ApiError) as error:
        client_with(handler).health()

    assert "Cannot reach the API" in str(error.value)
    assert BASE_URL in str(error.value)


def test_timeout_is_explained_plainly():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(ApiError) as error:
        client_with(handler).query("anything")

    assert "took too long" in str(error.value)


def test_generation_waits_longer_than_other_calls():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.extensions.get("timeout", {}).get("read"))
        return json_response(200, {"ok": True})

    api = client_with(handler)
    api.generate_resume({"name": "A"}, "job description")
    api.metrics()

    assert seen[0] == GENERATE_TIMEOUT
    assert seen[1] == DEFAULT_TIMEOUT
    assert GENERATE_TIMEOUT > 120


def test_html_answer_is_reported_as_a_wrong_address():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html><body>a web page</body></html>")

    with pytest.raises(ApiError) as error:
        client_with(handler).health()

    assert "did not return JSON" in str(error.value)
    assert "not the UI" in str(error.value)


def test_upload_sends_the_file_and_the_doc_type():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode("utf-8", errors="replace")
        seen["has_file"] = "resume.txt" in body
        seen["has_type"] = "job_description" in body
        return json_response(200, {"document_id": "abc", "chunks": 3})

    result = client_with(handler).ingest(
        "resume.txt", b"some resume text", "job_description"
    )

    assert result["chunks"] == 3
    assert seen["has_file"] and seen["has_type"]
