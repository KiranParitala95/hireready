"""Small rendering helpers shared by the screens."""

import streamlit as st

from ui.api_client import ApiError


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
