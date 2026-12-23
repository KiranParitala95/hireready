"""Structure-aware chunking.

A resume is a list of separate items, so it is split section, then entry, then
recursively. A job description is one connected whole, so it is split by section
only. The recursive splitter is the fallback for both, used only when a piece is
longer than the chunk size.
"""

import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import settings

MIN_CHUNK_CHARS = 50
BULLET = re.compile(r"^\s*([-•*•●]|\d+[.)])\s+")
YEAR = re.compile(r"\b(19|20)\d{2}\b|\b(present|current|till date|ongoing)\b", re.I)

RESUME_HEADINGS = {
    "summary": "SUMMARY",
    "professional summary": "SUMMARY",
    "career summary": "SUMMARY",
    "profile": "SUMMARY",
    "objective": "SUMMARY",
    "career objective": "SUMMARY",
    "about me": "SUMMARY",
    "skills": "SKILLS",
    "technical skills": "SKILLS",
    "core competencies": "SKILLS",
    "technologies": "SKILLS",
    "experience": "EXPERIENCE",
    "work experience": "EXPERIENCE",
    "professional experience": "EXPERIENCE",
    "employment": "EXPERIENCE",
    "employment history": "EXPERIENCE",
    "work history": "EXPERIENCE",
    "education": "EDUCATION",
    "academic background": "EDUCATION",
    "projects": "PROJECTS",
    "personal projects": "PROJECTS",
    "key projects": "PROJECTS",
    "certifications": "CERTIFICATIONS",
    "certificates": "CERTIFICATIONS",
    "licenses": "CERTIFICATIONS",
    "achievements": "ACHIEVEMENTS",
    "awards": "ACHIEVEMENTS",
    "publications": "PUBLICATIONS",
    "languages": "LANGUAGES",
    "interests": "INTERESTS",
    "hobbies": "INTERESTS",
}

JD_HEADINGS = {
    "about": "ABOUT",
    "about us": "ABOUT",
    "about the role": "ABOUT",
    "the role": "ABOUT",
    "overview": "ABOUT",
    "role overview": "ABOUT",
    "job description": "ABOUT",
    "responsibilities": "RESPONSIBILITIES",
    "key responsibilities": "RESPONSIBILITIES",
    "duties": "RESPONSIBILITIES",
    "what you will do": "RESPONSIBILITIES",
    "what you'll do": "RESPONSIBILITIES",
    "requirements": "REQUIREMENTS",
    "qualifications": "REQUIREMENTS",
    "required skills": "REQUIREMENTS",
    "must have": "REQUIREMENTS",
    "what we are looking for": "REQUIREMENTS",
    "what we're looking for": "REQUIREMENTS",
    "nice to have": "PREFERRED",
    "good to have": "PREFERRED",
    "preferred qualifications": "PREFERRED",
    "bonus points": "PREFERRED",
    "benefits": "BENEFITS",
    "perks": "BENEFITS",
    "what we offer": "BENEFITS",
    "compensation": "BENEFITS",
}

# Sections of a resume that hold repeated items, so they are split per entry.
ENTRY_SECTIONS = {"EXPERIENCE", "PROJECTS"}


@dataclass
class Chunk:
    """One stored passage, with the labels that link it to its neighbours."""

    text: str
    section: str
    entry_id: str = ""
    entry_title: str = ""


def heading_of(line: str, headings: dict[str, str]) -> str | None:
    """Returns the canonical section name when the line is a heading."""
    stripped = line.strip().rstrip(":").strip()
    if not stripped or BULLET.match(line):
        return None
    known = headings.get(stripped.lower())
    if known:
        return known
    # An unknown heading still looks like one: short, capitalised, no full stop.
    words = stripped.split()
    if (
        len(words) <= 4
        and len(stripped) <= 40
        and stripped == stripped.upper()
        and not stripped.endswith(".")
        and any(character.isalpha() for character in stripped)
    ):
        return stripped.upper()
    return None


def split_sections(text: str, headings: dict[str, str]) -> list[tuple[str, str]]:
    """Splits the document at its headings. Text before the first one is HEADER."""
    sections: list[tuple[str, list[str]]] = [("HEADER", [])]
    for line in text.split("\n"):
        name = heading_of(line, headings)
        if name:
            sections.append((name, []))
        else:
            sections[-1][1].append(line)
    return [
        (name, "\n".join(lines).strip())
        for name, lines in sections
        if "\n".join(lines).strip()
    ]


def split_entries(body: str) -> list[str]:
    """Splits a section into its separate items, one job or one project each."""
    lines = body.split("\n")
    starts = [
        index
        for index, line in enumerate(lines)
        if line.strip() and not BULLET.match(line) and YEAR.search(line)
    ]
    if not starts:
        blocks = [block.strip() for block in body.split("\n\n")]
        return [block for block in blocks if block]

    if starts[0] > 0:
        starts = [0] + starts
    entries = []
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        entry = "\n".join(lines[start:end]).strip()
        if entry:
            entries.append(entry)
    return entries


def split_long(text: str, header: str = "") -> list[str]:
    """Recursive fallback. Repeats the header so each piece stands alone."""
    budget = settings.chunk_size - (len(header) + 1 if header else 0)
    if len(text) <= settings.chunk_size:
        return [text]

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=max(budget, 200),
        chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    pieces = [piece.strip() for piece in splitter.split_text(text) if piece.strip()]
    if not header:
        return pieces
    return [
        piece if piece.startswith(header) else f"{header}\n{piece}" for piece in pieces
    ]


def chunk_resume(text: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section, body in split_sections(text, RESUME_HEADINGS):
        if section not in ENTRY_SECTIONS:
            for piece in split_long(body, header=section):
                chunks.append(Chunk(text=piece, section=section))
            continue

        for number, entry in enumerate(split_entries(body), start=1):
            entry_id = f"{section.lower()}_{number:03d}"
            title = entry.split("\n")[0].strip()
            for piece in split_long(entry, header=title):
                chunks.append(
                    Chunk(
                        text=piece,
                        section=section,
                        entry_id=entry_id,
                        entry_title=title,
                    )
                )
    return _drop_fragments(chunks)


def chunk_job_description(text: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section, body in split_sections(text, JD_HEADINGS):
        for piece in split_long(body, header=section):
            chunks.append(Chunk(text=piece, section=section))
    return _drop_fragments(chunks)


def chunk_document(text: str, doc_type: str) -> list[Chunk]:
    """Chunks by document type. Any type other than resume uses the JD rules."""
    chunks = chunk_resume(text) if doc_type == "resume" else chunk_job_description(text)
    if not chunks and text.strip():
        chunks = [Chunk(text=text.strip(), section="DOCUMENT")]
    return chunks


def _drop_fragments(chunks: list[Chunk]) -> list[Chunk]:
    """Removes stray pieces left by a split, such as a lone heading.

    A short section that was never split is kept: a skills line or a single
    degree is short but carries real content.
    """
    sizes: dict[tuple[str, str], int] = {}
    for chunk in chunks:
        key = (chunk.section, chunk.entry_id)
        sizes[key] = sizes.get(key, 0) + 1

    kept = [
        chunk
        for chunk in chunks
        if sizes[(chunk.section, chunk.entry_id)] == 1
        or len(chunk.text) >= MIN_CHUNK_CHARS
    ]
    return kept or chunks
