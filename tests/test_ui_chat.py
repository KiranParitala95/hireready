"""The chat screen: questions, answers with sources, filters and errors."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from ui.api_client import ApiError

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")

ANSWER = {
    "question": "Which databases has the candidate used?",
    "answer": "PostgreSQL and Redis, both on the Globex project.",
    "answered_from_documents": True,
    "sources": [
        {
            "source": 1,
            "document_id": "doc1",
            "filename": "resume.pdf",
            "doc_type": "resume",
            "section": "EXPERIENCE",
            "entry_title": "Backend Engineer, Globex",
            "score": 0.81,
            "excerpt": "Built services on PostgreSQL with Redis caching.",
        }
    ],
}


STORED = [
    {
        "document_id": "doc1",
        "filename": "resume.pdf",
        "doc_type": "resume",
        "chunks": 7,
    }
]


class StubClient:
    def __init__(
        self,
        result: dict | None = None,
        error: ApiError | None = None,
        documents: list[dict] | None = None,
    ):
        self.documents = STORED if documents is None else documents
        self.result = result if result is not None else ANSWER
        self.error = error
        self.calls: list[str] = []
        self.histories: list[list[dict]] = []
        self.list_calls = 0
        self.deleted: list[str] = []

    base_url = "http://127.0.0.1:8000"

    def health(self) -> dict:
        return {"status": "ok", "environment": "test"}

    def metrics(self) -> dict:
        return {}

    def delete_document(self, document_id: str) -> dict:
        self.deleted.append(document_id)
        self.documents = [
            item for item in self.documents if item["document_id"] != document_id
        ]
        return {"document_id": document_id, "deleted_chunks": 7}

    def list_documents(self) -> list[dict]:
        self.list_calls += 1
        return self.documents

    def query(self, question: str, doc_type=None, top_k=None, history=None) -> dict:
        self.calls.append(question)
        self.histories.append(history or [])
        if self.error:
            raise self.error
        return self.result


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


def ask(result, question: str):
    return result.chat_input[0].set_value(question).run()


def test_answer_and_sources_are_shown(monkeypatch):
    stub = StubClient()
    result = ask(start(monkeypatch, stub), "Which databases has the candidate used?")

    assert not result.exception
    text = rendered(result)
    assert "Which databases has the candidate used?" in text
    assert "PostgreSQL and Redis" in text
    assert "resume.pdf" in text
    assert "Backend Engineer, Globex" in text
    assert "Redis caching" in text


def test_the_question_is_sent_as_typed(monkeypatch):
    stub = StubClient()
    ask(start(monkeypatch, stub), "Summarise the job description.")

    assert stub.calls == ["Summarise the job description."]


def test_missing_answer_is_marked(monkeypatch):
    stub = StubClient({**ANSWER, "answered_from_documents": False, "sources": []})
    result = ask(start(monkeypatch, stub), "What is the expected salary?")

    assert "This was not found in your documents." in rendered(result)


def test_api_error_is_kept_in_the_conversation(monkeypatch):
    stub = StubClient(error=ApiError("Server is busy currently", 503, "req-42"))
    result = ask(start(monkeypatch, stub), "Which databases has the candidate used?")

    assert not result.exception
    text = rendered(result)
    assert "Server is busy currently" in text
    assert "req-42" in text


def test_clear_chat_empties_the_history(monkeypatch):
    result = ask(start(monkeypatch, StubClient()), "Which databases were used?")

    clear = next(button for button in result.button if button.label == "Clear chat")
    result = clear.click().run()

    assert "PostgreSQL and Redis" not in rendered(result)


def test_follow_up_carries_the_earlier_turns(monkeypatch):
    stub = StubClient()
    result = ask(start(monkeypatch, stub), "Which databases has the candidate used?")
    ask(result, "and Redis?")

    assert stub.histories[0] == []
    assert stub.histories[1] == [
        {"role": "user", "content": "Which databases has the candidate used?"},
        {"role": "assistant", "content": ANSWER["answer"]},
    ]


def test_the_document_list_is_not_refetched_on_every_redraw(monkeypatch):
    """A question redraws the app twice, and every redraw renders all tabs."""
    stub = StubClient()
    ask(start(monkeypatch, stub), "Which databases has the candidate used?")

    assert stub.list_calls == 1


def test_a_question_without_documents_costs_no_request(monkeypatch):
    stub = StubClient(documents=[])
    result = ask(start(monkeypatch, stub), "Which databases has the candidate used?")

    assert stub.calls == []
    assert "No documents are stored yet" in rendered(result)


def test_exit_clears_the_chat_and_removes_the_documents(monkeypatch):
    stub = StubClient()
    result = ask(start(monkeypatch, stub), "Which databases has the candidate used?")
    result = ask(result, "bye")

    text = rendered(result)
    assert stub.deleted == ["doc1"]
    assert "Session ended" in text
    assert "PostgreSQL and Redis" not in text


def test_a_sentence_containing_end_is_still_a_question(monkeypatch):
    stub = StubClient()
    ask(start(monkeypatch, stub), "When did the candidate's last role end?")

    assert stub.deleted == []
    assert stub.calls == ["When did the candidate's last role end?"]


def test_a_document_can_be_removed_from_the_chat_screen(monkeypatch):
    stub = StubClient()
    result = start(monkeypatch, stub)

    result.button(key="chat-remove-doc1").click().run()

    assert stub.deleted == ["doc1"]


def test_chat_screen_offers_its_own_upload(monkeypatch):
    result = start(monkeypatch, StubClient())

    assert result.button(key="chat-upload").disabled is True
    assert "Resume" in result.radio(key="chat-type").options


def test_clear_chat_is_disabled_before_any_question(monkeypatch):
    result = start(monkeypatch, StubClient())

    clear = next(button for button in result.button if button.label == "Clear chat")
    assert clear.disabled is True
