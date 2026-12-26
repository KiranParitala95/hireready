"""The chat screen: questions answered only from the uploaded documents."""

import html

import streamlit as st

from ui.api_client import ApiClient, ApiError
from ui.components import cached_documents
from ui.screens.documents import upload_form

NO_DOCUMENTS = (
    "No documents are stored yet. Open Add a document above, upload your resume "
    "or a job description, and then ask again."
)

MAX_QUESTION_CHARS = 500  # The API rejects anything longer.
MAX_TURNS_SENT = 6  # The API accepts six; enough for a follow-up to make sense.
TURN_CHARS = 2000  # The API's own per-turn limit.
CHAT_HEIGHT = 420
HISTORY_KEY = "chat_history"

# Bubbles, your message on the right and the answer on the left. The colours are
# translucent, so the screen works in both the light and the dark theme.
BUBBLE_CSS = """
<style>
.st-key-hr-chat [data-testid="stVerticalBlock"] { gap: 0.25rem; }
.hr-row { display: flex; width: 100%; }
.hr-row.right { justify-content: flex-end; }
.hr-bubble {
    max-width: 78%;
    padding: 0.5rem 0.8rem;
    border-radius: 0.8rem;
    line-height: 1.45;
    font-size: 0.95rem;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}
.hr-bubble.question { background: rgba(37, 99, 235, 0.22); border-top-right-radius: 0.2rem; }
.hr-bubble.answer { background: rgba(140, 140, 140, 0.20); border-top-left-radius: 0.2rem; }
.hr-bubble.failed { background: rgba(220, 38, 38, 0.20); border-top-left-radius: 0.2rem; }
.hr-note { font-size: 0.75rem; opacity: 0.65; margin: 0 0.2rem 0.3rem 0.2rem; }
</style>
"""


def render(client: ApiClient) -> None:
    st.markdown(BUBBLE_CSS, unsafe_allow_html=True)
    history = st.session_state.setdefault(HISTORY_KEY, [])

    heading, clear = st.columns([5, 1], vertical_alignment="bottom")
    heading.subheader("Ask about your documents")
    if clear.button("Clear chat", disabled=not history):
        st.session_state[HISTORY_KEY] = []
        st.rerun()

    with st.expander("Add a document", expanded=not history):
        upload_form(client, "chat")

    with st.container(height=CHAT_HEIGHT, border=True, key="hr-chat"):
        if not history:
            st.caption(
                "Upload a resume or a job description, then ask about it. Answers "
                "come only from your own documents and list the passages used."
            )
        for message in history:
            _show(message)
        waiting = bool(history) and history[-1]["role"] == "user"
        if waiting:
            # The question is already on screen, so the wait is visible below it.
            answer = _ask(client, history[-1]["content"], _turns_to_send(history[:-1]))

    question = st.chat_input("Ask a question", max_chars=MAX_QUESTION_CHARS)
    if waiting:
        history.append(answer)
        st.rerun()
    if question:
        # Shown first, answered on the next run, so the bubble appears at once.
        history.append({"role": "user", "content": question})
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
    with st.spinner("Searching your documents"):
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

    _bubble(message["content"], "left", "answer")
    if not message.get("grounded", True):
        _note("This was not found in your documents.")
    _sources(message.get("sources", []))


def _sources(sources: list[dict]) -> None:
    if not sources:
        return
    with st.expander(f"Sources ({len(sources)})", expanded=False):
        for source in sources:
            title = f"**{source['source']}. {source['filename']}** — {source['section']}"
            if source.get("entry_title"):
                title += f", {source['entry_title']}"
            st.markdown(title)
            st.caption(source["excerpt"])
