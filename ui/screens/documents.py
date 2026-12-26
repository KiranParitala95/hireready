"""The documents screen: upload, list and delete."""

import streamlit as st

from ui.api_client import ApiClient, ApiError
from ui.components import cached_documents, forget_documents, show_error

ALLOWED_TYPES = ["pdf", "docx", "txt", "md"]
DOC_TYPES = {"Resume": "resume", "Job description": "job_description"}


def render(client: ApiClient) -> None:
    st.subheader("Your documents")
    upload_form(client, "documents")
    st.divider()
    _document_list(client)


def upload_form(client: ApiClient, key_prefix: str) -> None:
    """Shared with the chat screen, so the keys must differ per screen."""
    uploaded = st.file_uploader(
        "Upload a resume or a job description",
        type=ALLOWED_TYPES,
        accept_multiple_files=False,
        key=f"{key_prefix}-file",
    )
    st.caption(
        "PDF, DOCX, TXT or MD, up to 5 MB. A scanned PDF has no text in it and must "
        "be converted first. The first upload takes a few seconds while the "
        "embedding model loads."
    )
    label = st.radio("Type", list(DOC_TYPES), horizontal=True, key=f"{key_prefix}-type")

    # The picker keeps the file after an upload, so the same press could store
    # it twice. The last upload is remembered and refused politely.
    done_key = f"{key_prefix}-last-upload"
    chosen = (uploaded.name, uploaded.size, label) if uploaded else None

    if st.button(
        "Upload",
        type="primary",
        disabled=uploaded is None,
        key=f"{key_prefix}-upload",
    ):
        if st.session_state.get(done_key) == chosen:
            st.info(
                f"{uploaded.name} is already stored. Choose another file, or "
                "delete it in the Documents tab first."
            )
            return
        with st.spinner("Reading, chunking and embedding the document"):
            try:
                result = client.ingest(
                    uploaded.name, uploaded.getvalue(), DOC_TYPES[label]
                )
            except ApiError as error:
                show_error(error)
                return
        forget_documents()
        st.session_state[done_key] = chosen
        st.success(
            f"Stored {result['filename']} as {result['doc_type']}: "
            f"{result['chunks']} chunks from {result['characters']} characters."
        )


def _document_list(client: ApiClient) -> None:
    try:
        documents = cached_documents(client)
    except ApiError as error:
        show_error(error)
        return

    if not documents:
        st.info("No documents yet. Upload a resume or a job description to start.")
        return

    st.markdown(f"**Stored documents: {len(documents)}**")
    header = st.columns([4, 2, 1, 1])
    for column, title in zip(header, ("File", "Type", "Chunks", "")):
        column.markdown(f"**{title}**" if title else "")

    for document in documents:
        row = st.columns([4, 2, 1, 1])
        row[0].write(document["filename"])
        row[1].write(document["doc_type"])
        row[2].write(document["chunks"])
        if row[3].button("Delete", key=f"delete-{document['document_id']}"):
            _delete(client, document)


def _delete(client: ApiClient, document: dict) -> None:
    try:
        client.delete_document(document["document_id"])
    except ApiError as error:
        show_error(error)
        return
    forget_documents()
    st.success(f"Deleted {document['filename']}.")
    st.rerun()
