"""The root signpost, and one error shape for every failure including 404."""

from fastapi.testclient import TestClient

from app.core import metrics
from app.main import app

client = TestClient(app)


def test_root_tells_the_visitor_where_to_go():
    response = client.get("/")

    body = response.json()
    assert response.status_code == 200
    assert body["service"] == "HireReady"
    assert body["version"] == metrics.VERSION
    assert body["docs"] == "/docs"


def test_unknown_path_uses_our_error_shape():
    response = client.get("/no-such-page")

    body = response.json()
    assert response.status_code == 404
    assert set(body) == {"error", "request_id"}
    assert "detail" not in body
    assert response.headers["X-Request-ID"] == body["request_id"]


def test_wrong_method_uses_our_error_shape():
    response = client.post("/health")

    body = response.json()
    assert response.status_code == 405
    assert set(body) == {"error", "request_id"}
