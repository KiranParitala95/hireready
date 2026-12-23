"""Section, entry and fallback chunking."""

from app.core.config import settings
from app.rag.chunk import chunk_document, heading_of, split_entries, RESUME_HEADINGS
from tests.conftest import sample_jd_text, sample_resume_text


def test_resume_is_split_by_section():
    chunks = chunk_document(sample_resume_text(), "resume")
    sections = {chunk.section for chunk in chunks}

    assert {"SUMMARY", "SKILLS", "EXPERIENCE", "EDUCATION"} <= sections


def test_each_job_becomes_its_own_entry():
    chunks = chunk_document(sample_resume_text(), "resume")
    experience = [chunk for chunk in chunks if chunk.section == "EXPERIENCE"]
    entry_ids = {chunk.entry_id for chunk in experience}

    assert entry_ids == {"experience_001", "experience_002"}
    acme = next(chunk for chunk in experience if "Acme" in chunk.entry_title)
    assert "billing" in acme.text
    assert "Globex" not in acme.text


def test_long_entry_is_split_and_keeps_its_header():
    bullets = "\n".join(
        f"- Delivered feature number {number} for the enterprise billing platform "
        "and reduced manual effort for the finance team."
        for number in range(1, 16)
    )
    text = f"EXPERIENCE\nSenior Engineer, Acme Technologies, 2024 to 2026\n{bullets}"

    chunks = chunk_document(text, "resume")

    assert len(chunks) > 1
    assert all(chunk.entry_id == "experience_001" for chunk in chunks)
    assert all(chunk.text.startswith("Senior Engineer, Acme") for chunk in chunks)
    assert all(len(chunk.text) <= settings.chunk_size for chunk in chunks)


def test_job_description_is_split_by_section_without_entries():
    chunks = chunk_document(sample_jd_text(), "job_description")
    sections = {chunk.section for chunk in chunks}

    assert {"ABOUT", "RESPONSIBILITIES", "REQUIREMENTS"} <= sections
    assert all(chunk.entry_id == "" for chunk in chunks)


def test_headings_and_bullets_are_told_apart():
    assert heading_of("Work Experience", RESUME_HEADINGS) == "EXPERIENCE"
    assert heading_of("SKILLS:", RESUME_HEADINGS) == "SKILLS"
    assert heading_of("- Built REST APIs in 2024", RESUME_HEADINGS) is None
    assert heading_of("Built REST APIs for billing clients.", RESUME_HEADINGS) is None


def test_entries_fall_back_to_blank_lines_when_no_dates():
    body = "Payments API\n- Built the service.\n\nSearch Tool\n- Built the index."

    entries = split_entries(body)

    assert len(entries) == 2
    assert entries[0].startswith("Payments API")
