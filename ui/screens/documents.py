"""The documents screen: upload, list and delete."""

import streamlit as st

from ui.api_client import ApiClient, ApiError
from ui.components import show_error

ALLOWED_TYPES = ["pdf", "docx", "txt", "md"]
DOC_TYPES = {"Resume": "resume", "Job description": "job_description"}


def render(client: ApiClient) -> None:
    st.subheader("Your documents")
    _upload_form(client)
    st.divider()
    _document_list(client)


def _upload_form(client: ApiClient) -> None:
    uploaded = st.file_uploader(
        "Upload a resume or a job description",
        type=ALLOWED_TYPES,
        accept_multiple_files=False,
    )
    st.caption(
        "PDF, DOCX, TXT or MD, up to 5 MB. A scanned PDF has no text in it and must "
        "be converted first. The first upload takes a few seconds while the "
        "embedding model loads."
    )
    label = st.radio("Type", list(DOC_TYPES), horizontal=True)

    if st.button("Upload", type="primary", disabled=uploaded is None):
        with st.spinner("Reading, chunking and embedding the document"):
            try:
                result = client.ingest(
                    uploaded.name, uploaded.getvalue(), DOC_TYPES[label]
                )
            except ApiError as error:
                show_error(error)
                return
        st.success(
            f"Stored {result['filename']} as {result['doc_type']}: "
            f"{result['chunks']} chunks from {result['characters']} characters."
        )


def _document_list(client: ApiClient) -> None:
    try:
        documents = client.list_documents()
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
    st.success(f"Deleted {document['filename']}.")
    st.rerun()
