"""Storage, retrieval, replacement and deletion in ChromaDB."""

from app.rag.chunk import chunk_document
from tests.conftest import sample_jd_text, sample_resume_text


def load_resume(store, document_id: str = "doc1") -> int:
    chunks = chunk_document(sample_resume_text(), "resume")
    return store.add_document(document_id, "resume.txt", "resume", chunks)


def test_document_is_stored_and_listed(rag_store):
    stored = load_resume(rag_store)

    documents = rag_store.list_documents()

    assert stored > 0
    assert documents == [
        {
            "document_id": "doc1",
            "filename": "resume.txt",
            "doc_type": "resume",
            "chunks": stored,
        }
    ]


def test_search_returns_the_relevant_section(rag_store):
    load_resume(rag_store)

    matches = rag_store.search("which databases and docker skills", top_k=3)

    assert matches
    assert matches[0].score > 0
    assert any("PostgreSQL" in match.text for match in matches)


def test_search_can_be_limited_to_one_document_type(rag_store):
    load_resume(rag_store)
    rag_store.add_document(
        "doc2", "jd.txt", "job_description", chunk_document(sample_jd_text(), "job_description")
    )

    matches = rag_store.search("python experience required", doc_type="job_description")

    assert matches
    assert {match.doc_type for match in matches} == {"job_description"}


def test_reupload_replaces_the_earlier_chunks(rag_store):
    first = load_resume(rag_store)
    second = rag_store.add_document(
        "doc1", "resume.txt", "resume", chunk_document("SUMMARY\n" + "x" * 80, "resume")
    )

    documents = rag_store.list_documents()

    assert first > second
    assert documents[0]["chunks"] == second


def test_entry_chunks_return_the_whole_job_in_order(rag_store):
    bullets = "\n".join(
        f"- Delivered feature number {number} for the billing platform and cut "
        "manual effort for the finance team."
        for number in range(1, 16)
    )
    text = f"EXPERIENCE\nSenior Engineer, Acme Technologies, 2024 to 2026\n{bullets}"
    rag_store.add_document(
        "doc3", "resume.txt", "resume", chunk_document(text, "resume")
    )

    siblings = rag_store.entry_chunks("doc3", "experience_001")

    assert len(siblings) > 1
    assert [match.chunk_index for match in siblings] == sorted(
        match.chunk_index for match in siblings
    )


def test_delete_removes_every_chunk(rag_store):
    stored = load_resume(rag_store)

    deleted = rag_store.delete_document("doc1")

    assert deleted == stored
    assert rag_store.list_documents() == []
    assert rag_store.delete_document("doc1") == 0
