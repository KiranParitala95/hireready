"""Small rendering helpers shared by the screens."""

import time

import streamlit as st

from ui.api_client import ApiClient, ApiError

DOCUMENTS_CACHE = "documents_cache"
DOCUMENTS_TTL = 15.0


def cached_documents(client: ApiClient) -> list[dict]:
    """Every redraw renders all tabs, and a chat question causes two redraws.

    Without this cache the document list alone would spend the API's limit of
    20 requests a minute, and the question itself would be refused with 429.
    """
    cached = st.session_state.get(DOCUMENTS_CACHE)
    if cached and time.monotonic() - cached[0] < DOCUMENTS_TTL:
        return cached[1]
    documents = client.list_documents()
    st.session_state[DOCUMENTS_CACHE] = (time.monotonic(), documents)
    return documents


def forget_documents() -> None:
    """After an upload or a delete the list must be read again."""
    st.session_state.pop(DOCUMENTS_CACHE, None)


def show_error(error: ApiError) -> None:
    """One readable line, with the request id underneath for tracing."""
    st.error(str(error))
    if error.request_id:
        st.caption(f"Request id: {error.request_id}")


def lines_to_list(text: str) -> list[str]:
    """A text area with one item per line becomes a list."""
    return [line.strip() for line in text.splitlines() if line.strip()]


def bullet_list(items: list[str]) -> None:
    for item in items:
        st.markdown(f"- {item}")


def chips(label: str, items: list[str]) -> None:
    st.markdown(f"**{label}**")
    st.write(", ".join(items) if items else "None")
