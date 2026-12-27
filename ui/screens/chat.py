"""The chat screen: questions answered only from the uploaded documents."""

import html

import streamlit as st

from ui import theme
from ui.api_client import ApiClient, ApiError
from ui.components import cached_documents, forget_documents, show_error
from ui.screens.documents import upload_form

NO_DOCUMENTS = (
    "No documents are stored yet. Open Add a document above, upload your resume "
    "or a job description, and then ask again."
)

# A session ends on one of these words alone, never inside a sentence, so an
# ordinary question such as "how do I end a contract" is unaffected.
END_WORDS = {"exit", "bye", "goodbye", "end", "quit", "close", "stop"}

MAX_QUESTION_CHARS = 500  # The API rejects anything longer.
MAX_TURNS_SENT = 6  # The API accepts six; enough for a follow-up to make sense.
TURN_CHARS = 2000  # The API's own per-turn limit.
CHAT_HEIGHT = 420
HISTORY_KEY = "chat_history"


def render(client: ApiClient) -> None:
    history = st.session_state.setdefault(HISTORY_KEY, [])

    heading, clear = st.columns([5, 1], vertical_alignment="bottom")
    heading.subheader("Ask about your documents")
    if clear.button("Clear chat", disabled=not history):
        st.session_state[HISTORY_KEY] = []
        st.rerun()

    with st.expander("Add a document", expanded=not history):
        upload_form(client, "chat")
    _document_strip(client)

    note = st.session_state.pop("chat_closing_note", "")
    if note:
        st.success(note)

    with st.container(height=CHAT_HEIGHT, border=True, key="hr-chat"):
        if not history:
            st.caption(
                "Upload a resume or a job description, then ask about it. Answers "
                "come only from your own documents and list the passages used. "
                "Type exit or bye to end the session and remove your documents."
            )
        for message in history:
            _show(message)
        waiting = bool(history) and history[-1]["role"] == "user"
        if waiting:
            # The question is already on screen, so the wait is visible below it.
            theme.typing()
            answer = _ask(client, history[-1]["content"], _turns_to_send(history[:-1]))

    question = st.chat_input("Ask a question", max_chars=MAX_QUESTION_CHARS)
    if waiting:
        history.append(answer)
        st.rerun()
    if question:
        if question.strip().strip(".!?,").lower() in END_WORDS:
            _end_session(client)
            return
        # Shown first, answered on the next run, so the bubble appears at once.
        history.append({"role": "user", "content": question})
        st.rerun()


def _document_strip(client: ApiClient) -> None:
    """The documents in play, each with a cross to take it out at once."""
    try:
        documents = cached_documents(client)
    except ApiError as error:
        show_error(error)
        return
    if not documents:
        return

    st.caption("In use")
    columns = st.columns(min(len(documents), 4))
    for position, document in enumerate(documents):
        column = columns[position % len(columns)]
        if column.button(
            f"✕  {document['filename']}",
            key=f"chat-remove-{document['document_id']}",
            help="Remove this document",
        ):
            _remove(client, document["document_id"])


def _remove(client: ApiClient, document_id: str) -> None:
    try:
        client.delete_document(document_id)
    except ApiError as error:
        show_error(error)
        return
    forget_documents()
    st.rerun()


def _end_session(client: ApiClient) -> None:
    """exit, bye or end: the chat is cleared and the documents are removed."""
    removed = 0
    try:
        for document in cached_documents(client):
            client.delete_document(document["document_id"])
            removed += 1
    except ApiError as error:
        show_error(error)
    forget_documents()
    st.session_state[HISTORY_KEY] = []
    st.session_state["chat_closing_note"] = (
        f"Session ended. The chat was cleared and {removed} document"
        f"{'' if removed == 1 else 's'} removed."
    )
    st.rerun()


def _turns_to_send(history: list[dict]) -> list[dict]:
    """The last few turns, so a follow-up is understood. Errors are left out."""
    usable = [
        {"role": message["role"], "content": message["content"][:TURN_CHARS]}
        for message in history
        if not message.get("error")
    ]
    return usable[-MAX_TURNS_SENT:]


def _ask(client: ApiClient, question: str, history: list[dict]) -> dict:
    """One call over every stored document. A failure is kept in the history."""
    with st.spinner("Searching your documents", show_time=False):
        try:
            # Nothing stored means nothing to search, so no request is sent.
            if not cached_documents(client):
                return {"role": "assistant", "content": NO_DOCUMENTS, "grounded": False}
            result = client.query(question, history=history)
        except ApiError as error:
            return {
                "role": "assistant",
                "content": str(error),
                "error": True,
                "request_id": error.request_id,
            }
    return {
        "role": "assistant",
        "content": result["answer"],
        "sources": result.get("sources", []),
        "grounded": result.get("answered_from_documents", True),
    }


def _bubble(text: str, side: str, style: str) -> None:
    body = html.escape(text)
    st.markdown(
        f'<div class="hr-row {side}"><div class="hr-bubble {style}">{body}</div></div>',
        unsafe_allow_html=True,
    )


def _note(text: str) -> None:
    st.markdown(
        f'<div class="hr-note">{html.escape(text)}</div>', unsafe_allow_html=True
    )


def _show(message: dict) -> None:
    if message["role"] == "user":
        _bubble(message["content"], "right", "question")
        return

    if message.get("error"):
        _bubble(message["content"], "left", "failed")
        if message.get("request_id"):
            _note(f"Request id: {message['request_id']}")
        return

    grounded = message.get("grounded", True)
    _bubble(message["content"], "left", "answer")
    if not grounded:
        _note("This was not found in your documents.")
    _sources(message.get("sources", []), grounded)


def _sources(sources: list[dict], grounded: bool = True) -> None:
    """When nothing answered the question, these were only searched, not used."""
    if not sources:
        return
    label = "Sources" if grounded else "Passages searched"
    with st.expander(f"{label} ({len(sources)})", expanded=False):
        for source in sources:
            title = f"**{source['source']}. {source['filename']}** — {source['section']}"
            if source.get("entry_title"):
                title += f", {source['entry_title']}"
            st.markdown(title)
            st.caption(source["excerpt"])
