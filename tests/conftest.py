"""Shared test setup.

No test may reach Groq. Three layers enforce that: outbound sockets are blocked,
the Groq keys are replaced with dummies, and every agent is given a fake model.
"""

import re
import socket
from zlib import crc32

import pytest

from app.agents.llm import AgentResult
from app.agents.models import (
    AtsReport,
    ProfileAnalysis,
    ProfileInput,
    ResumeDraft,
    ReviewReport,
)
from app.core import metrics
from app.core.config import settings
from app.core.rate_limit import limiter

TEST_API_KEY = "test-key-123"
TEST_ADMIN_KEY = "test-admin-key-999"

GROQ_KEY_FIELDS = (
    "groq_api_key",
    "groq_api_key_analyzer",
    "groq_api_key_ats",
    "groq_api_key_writer",
    "groq_api_key_reviewer",
    "groq_api_key_rag",
)


LOOPBACK = {"127.0.0.1", "::1", "localhost", "0.0.0.0"}


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    """Fails the test if any code tries to reach a host outside this machine.

    Loopback stays open because the Windows event loop and the test client use
    local sockets internally.
    """
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def host_of(address) -> str:
        return address[0] if isinstance(address, tuple) else str(address)

    def guarded_connect(self, address, *args, **kwargs):
        if host_of(address) in LOOPBACK:
            return real_connect(self, address, *args, **kwargs)
        raise RuntimeError(
            f"Test tried to reach {host_of(address)}. "
            "Outbound network access is blocked in tests. Use a fake model."
        )

    def guarded_connect_ex(self, address, *args, **kwargs):
        if host_of(address) in LOOPBACK:
            return real_connect_ex(self, address, *args, **kwargs)
        raise RuntimeError(
            f"Test tried to reach {host_of(address)}. "
            "Outbound network access is blocked in tests. Use a fake model."
        )

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)


@pytest.fixture(autouse=True)
def test_settings(monkeypatch):
    """Dummy Groq keys and a known API key, so nothing real can be charged."""
    for field in GROQ_KEY_FIELDS:
        monkeypatch.setattr(settings, field, "gsk_dummy_key_for_tests")
    monkeypatch.setattr(settings, "api_keys", TEST_API_KEY)
    monkeypatch.setattr(settings, "admin_api_keys", TEST_ADMIN_KEY)
    limiter.reset()
    metrics.reset()


class FakeModel:
    """Stands in for StructuredModel, returning prepared outputs in order."""

    def __init__(self, *outputs) -> None:
        self.outputs = list(outputs)
        self.calls: list[tuple[str, str]] = []

    async def call(self, schema, system_prompt: str, user_prompt: str) -> AgentResult:
        self.calls.append((system_prompt, user_prompt))
        output = self.outputs[min(len(self.calls) - 1, len(self.outputs) - 1)]
        return AgentResult(output=output, input_tokens=100, output_tokens=50)

    @property
    def call_count(self) -> int:
        return len(self.calls)


class FakeEmbedder:
    """Word-overlap vectors, so retrieval is testable without downloading a model."""

    dimensions = 64

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        words = re.findall(r"[a-z0-9]+", text.lower())
        for word in words:
            vector[crc32(word.encode()) % self.dimensions] += 1.0
        length = sum(value * value for value in vector) ** 0.5
        return [value / length for value in vector] if length else vector

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


@pytest.fixture
def rag_store(tmp_path):
    """A real ChromaDB store in a temporary folder, with the fake embedder."""
    from app.rag.store import DocumentStore

    return DocumentStore(path=str(tmp_path / "chroma"), embedder=FakeEmbedder())


def sample_resume_text() -> str:
    return (
        "KIRAN PARITALA\n"
        "kiran@example.com | 9999999999\n\n"
        "SUMMARY\n"
        "Backend engineer with two years of experience in Python and FastAPI "
        "services for enterprise clients.\n\n"
        "SKILLS\n"
        "Python, FastAPI, PostgreSQL, Docker, SQL, Git\n\n"
        "EXPERIENCE\n"
        "Software Engineer, Acme Technologies, 2024 to 2026\n"
        "- Built REST APIs in FastAPI serving twelve endpoints for billing.\n"
        "- Tuned PostgreSQL queries and cut report time by forty percent.\n"
        "Intern, Globex Systems, 2023 to 2024\n"
        "- Wrote data cleaning scripts in Python for the analytics team.\n\n"
        "EDUCATION\n"
        "B.Tech Computer Science, Anna University, 2024\n"
    )


def sample_jd_text() -> str:
    return (
        "Backend Engineer\n\n"
        "ABOUT THE ROLE\n"
        "We build payment APIs used by enterprise clients across India.\n\n"
        "RESPONSIBILITIES\n"
        "- Design and deploy REST APIs in Python.\n"
        "- Own database schema changes in PostgreSQL.\n"
        "- Support CI/CD pipelines and containerised deployments.\n\n"
        "REQUIREMENTS\n"
        "- Three years of Python experience, including FastAPI or Django.\n"
        "- Working knowledge of Docker and cloud deployment.\n"
    )


def sample_profile() -> ProfileInput:
    return ProfileInput(
        name="Kiran Paritala",
        email="kiran@example.com",
        phone="9999999999",
        skills=["Python", "FastAPI", "SQL"],
        # The sample draft quotes "12 endpoints", so the profile must state it:
        # the grounding check refuses a number the candidate never claimed.
        experience=[
            "Software Engineer at Acme, 2024 to 2026, built REST APIs serving "
            "12 endpoints"
        ],
        education=["B.Tech Computer Science, 2024"],
        projects=["HireReady, a multi-agent resume tool"],
        certifications=[],
    )


def sample_job_description() -> str:
    return (
        "We are hiring a backend engineer with strong Python and FastAPI skills. "
        "Experience with Docker, PostgreSQL and CI/CD pipelines is required. "
        "The role involves building and deploying REST APIs for enterprise clients."
    )


def sample_analysis() -> ProfileAnalysis:
    return ProfileAnalysis(
        candidate_level="junior",
        primary_domain="backend development",
        years_experience=2.0,
        key_strengths=["Python", "FastAPI"],
        gaps=["no Docker experience"],
    )


def sample_ats() -> AtsReport:
    return AtsReport(
        ats_score=72,
        matched_keywords=["Python", "FastAPI"],
        missing_keywords=["Docker", "CI/CD"],
        formatting_suggestions=["use a single-column layout"],
        role_alignment="Good language match, weaker on deployment tooling",
    )


def sample_resume(summary: str = "Backend engineer with two years of experience.") -> ResumeDraft:
    return ResumeDraft(
        professional_summary=summary,
        experience_bullets=["Built REST APIs in FastAPI serving 12 endpoints."],
        skills_section=["Python", "FastAPI", "SQL"],
        project_descriptions=["HireReady, a multi-agent resume generator."],
    )


def sample_review(
    score: int = 9,
    hard_failures: list[str] | None = None,
) -> ReviewReport:
    failures = hard_failures or []
    return ReviewReport(
        professionalism_score=score,
        hard_failures=failures,
        suggestions=["quantify the second bullet"],
        is_acceptable=not failures,
    )
