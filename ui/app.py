"""HireReady UI.

Run it with:  streamlit run ui/app.py
The API must be running separately, by default at http://127.0.0.1:8000
"""

import sys
from pathlib import Path

import streamlit as st

# Allows "streamlit run ui/app.py" from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ui import api_client  # noqa: E402
from ui.api_client import ApiError  # noqa: E402
from ui.screens import generate  # noqa: E402

st.set_page_config(page_title="HireReady", page_icon="📄", layout="wide")


def sidebar_client() -> api_client.ApiClient:
    """Connection settings. Pre-filled from the environment, editable here."""
    st.sidebar.title("HireReady")
    st.sidebar.caption("Resume and job-fit copilot")

    base_url = st.sidebar.text_input("API URL", value=api_client.env_base_url())
    api_key = st.sidebar.text_input(
        "API key", value=api_client.env_api_key(), type="password"
    )
    client = api_client.ApiClient(base_url=base_url, api_key=api_key)

    if st.sidebar.button("Check connection"):
        try:
            health = client.health()
            st.sidebar.success(f"Connected. Environment: {health.get('environment')}")
        except ApiError as error:
            st.sidebar.error(str(error))

    if not api_key:
        st.sidebar.warning("No API key set. Enter it above to use the app.")
    return client


def main() -> None:
    client = sidebar_client()
    resume_tab, documents_tab, chat_tab, status_tab = st.tabs(
        ["Resume", "Documents", "Chat", "Status"]
    )

    with resume_tab:
        generate.render(client)
    with documents_tab:
        st.info("Document upload arrives in step 3.")
    with chat_tab:
        st.info("Chat over your documents arrives in step 4.")
    with status_tab:
        st.info("Health and metrics arrive in step 5.")


main()
