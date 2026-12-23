"""Text extraction from the supported file types."""

import io

import pytest
from docx import Document

from app.rag.extract import EmptyDocument, UnsupportedFileType, extract_text
from tests.conftest import sample_resume_text


def test_text_file_is_read_and_tidied():
    raw = b"SUMMARY   \r\n\r\n\r\n\r\nBackend engineer with two years of experience."
    text = extract_text("resume.txt", raw)

    assert text.startswith("SUMMARY")
    assert "\r" not in text
    assert "\n\n\n" not in text


def test_docx_paragraphs_and_tables_are_read():
    document = Document()
    for line in sample_resume_text().split("\n"):
        document.add_paragraph(line)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Certification"
    table.rows[0].cells[1].text = "AWS Cloud Practitioner"
    buffer = io.BytesIO()
    document.save(buffer)

    text = extract_text("resume.docx", buffer.getvalue())

    assert "Software Engineer, Acme Technologies" in text
    assert "AWS Cloud Practitioner" in text


def test_unsupported_file_type_is_refused():
    with pytest.raises(UnsupportedFileType):
        extract_text("resume.pages", b"anything")


def test_file_without_readable_text_is_refused():
    with pytest.raises(EmptyDocument):
        extract_text("scan.txt", b"   \n  \n")
