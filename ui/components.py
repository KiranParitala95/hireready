"""Small rendering helpers shared by the screens."""

import html
import time

import streamlit as st

from ui.api_client import ApiClient, ApiError

DOCUMENTS_CACHE = "documents_cache"
# Long enough that a question and its two redraws cost one read, not three.
# Anything that changes the data clears its own key at once.
CACHE_TTL = 60.0


def cached(key: str, loader) -> object:
    """Every redraw renders all four tabs, and a chat question costs two redraws.

    Without this cache the background reads alone would spend the API's limit
    of 60 requests a minute, and the real work would be refused with 429.
    """
    entry = st.session_state.get(key)
    if entry and time.monotonic() - entry[0] < CACHE_TTL:
        return entry[1]
    value = loader()
    st.session_state[key] = (time.monotonic(), value)
    return value


def forget(key: str) -> None:
    st.session_state.pop(key, None)


def cached_documents(client: ApiClient) -> list[dict]:
    return cached(DOCUMENTS_CACHE, client.list_documents)


def forget_documents() -> None:
    """After an upload or a delete the list must be read again."""
    forget(DOCUMENTS_CACHE)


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


def chips(label: str, items: list[str], tone: str = "plain") -> None:  # noqa: D401
    """Blue for what is present, yellow for what is missing, plain otherwise."""
    st.markdown(f"**{label}**")
    if not items:
        st.caption("None")
        return
    marks = "".join(
        f'<span class="hr-chip {tone}">{html.escape(str(item))}</span>'
        for item in items
    )
    st.markdown(marks, unsafe_allow_html=True)
