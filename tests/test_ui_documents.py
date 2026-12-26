"""The documents screen: empty state, listing, deleting and errors."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ui.api_client import ApiError

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")

SAMPLE_DOCUMENTS = [
    {
        "document_id": "doc1",
        "filename": "resume.pdf",
        "doc_type": "resume",
        "chunks": 7,
    },
    {
        "document_id": "doc2",
        "filename": "backend_role.txt",
        "doc_type": "job_description",
        "chunks": 3,
    },
]


class StubClient:
    def __init__(self, documents=None, list_error: ApiError | None = None) -> None:
        self.documents = list(documents or [])
        self.list_error = list_error
        self.deleted: list[str] = []

    base_url = "http://127.0.0.1:8000"

    def health(self) -> dict:
        return {"status": "ok", "environment": "test"}

    def metrics(self) -> dict:
        return {}

    def list_documents(self) -> list[dict]:
        if self.list_error:
            raise self.list_error
        return self.documents

    def delete_document(self, document_id: str) -> dict:
        self.deleted.append(document_id)
        self.documents = [
            item for item in self.documents if item["document_id"] != document_id
        ]
        return {"document_id": document_id, "deleted_chunks": 7}


def start(monkeypatch, stub: StubClient) -> AppTest:
    from ui import api_client

    monkeypatch.setattr(api_client, "ApiClient", lambda **kwargs: stub)
    monkeypatch.setenv("HIREREADY_API_KEY", "test-key-123")
    return AppTest.from_file(APP, default_timeout=30).run()


def rendered(result) -> str:
    parts = []
    for name in ("markdown", "caption", "info", "success", "warning", "error", "text"):
        parts += [str(element.value) for element in result.get(name)]
    return " ".join(parts)


def test_empty_state_invites_an_upload(monkeypatch):
    result = start(monkeypatch, StubClient(documents=[]))

    assert not result.exception
    assert "No documents yet" in rendered(result)


def test_stored_documents_are_listed(monkeypatch):
    result = start(monkeypatch, StubClient(SAMPLE_DOCUMENTS))

    text = rendered(result)
    assert "Stored documents: 2" in text
    assert "resume.pdf" in text
    assert "backend_role.txt" in text
    assert "job_description" in text


def test_delete_removes_the_row(monkeypatch):
    stub = StubClient(SAMPLE_DOCUMENTS)
    result = start(monkeypatch, stub)

    result.button(key="delete-doc1").click().run()

    text = rendered(result)
    assert stub.deleted == ["doc1"]
    assert "resume.pdf" not in text
    assert "backend_role.txt" in text


def test_store_failure_is_shown_as_a_message(monkeypatch):
    error = ApiError(
        "Document service is unavailable, please try again later", 503, "req-77"
    )
    result = start(monkeypatch, StubClient(list_error=error))

    assert not result.exception
    text = rendered(result)
    assert "Document service is unavailable" in text
    assert "req-77" in text


def test_upload_button_is_disabled_until_a_file_is_chosen(monkeypatch):
    result = start(monkeypatch, StubClient())

    assert result.button(key="documents-upload").disabled is True


@pytest.mark.parametrize("doc_type", ["Resume", "Job description"])
def test_both_document_types_are_offered(monkeypatch, doc_type):
    result = start(monkeypatch, StubClient())

    assert doc_type in result.radio(key="documents-type").options
