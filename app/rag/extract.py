"""Turns an uploaded file into plain text."""

import io
import re

import pdfplumber
from docx import Document

SUPPORTED_SUFFIXES = (".pdf", ".docx", ".txt", ".md")


class UnsupportedFileType(ValueError):
    """Raised when the uploaded file is not a PDF, DOCX or text file."""


class EmptyDocument(ValueError):
    """Raised when a file holds no readable text, such as a scanned PDF."""


def suffix_of(filename: str) -> str:
    return filename[filename.rfind(".") :].lower() if "." in filename else ""


def extract_text(filename: str, data: bytes) -> str:
    """Reads a PDF, DOCX or text file and returns its text, whitespace tidied."""
    suffix = suffix_of(filename)
    if suffix == ".pdf":
        text = _from_pdf(data)
    elif suffix == ".docx":
        text = _from_docx(data)
    elif suffix in (".txt", ".md"):
        text = data.decode("utf-8", errors="replace")
    else:
        raise UnsupportedFileType(
            f"Unsupported file type '{suffix or filename}'. "
            f"Allowed: {', '.join(SUPPORTED_SUFFIXES)}"
        )

    text = tidy(text)
    if len(text) < 50:
        raise EmptyDocument(
            "No readable text found. A scanned PDF needs to be converted first."
        )
    return text


def _from_pdf(data: bytes) -> str:
    pages = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    return "\n".join(pages)


def _from_docx(data: bytes) -> str:
    document = Document(io.BytesIO(data))
    lines = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(lines)


# A PDF often draws its bullets with font-private characters, which come out of
# extraction as boxes. They carry no meaning, so they are dropped.
UNPRINTABLE = re.compile(r"[-�]")


def tidy(text: str) -> str:
    """Normalises line endings, trims trailing spaces, collapses blank runs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = UNPRINTABLE.sub(" ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
