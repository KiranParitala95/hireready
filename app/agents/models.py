"""Pydantic models for every agent input and output.

Agent outputs are sent to Groq as a JSON schema in strict mode, which requires
every field to be present. Optional values are therefore declared as a union
with None rather than being left out.
"""

from pydantic import BaseModel, Field


class ProfileInput(BaseModel):
    """The candidate details supplied by the caller."""

    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    skills: list[str] = Field(min_length=1, max_length=60)
    experience: list[str] = Field(default_factory=list, max_length=30)
    education: list[str] = Field(default_factory=list, max_length=15)
    projects: list[str] = Field(default_factory=list, max_length=20)
    certifications: list[str] = Field(default_factory=list, max_length=20)


class ProfileAnalysis(BaseModel):
    """Output of the Profile Analyzer."""

    candidate_level: str
    primary_domain: str
    years_experience: float
    key_strengths: list[str]
    gaps: list[str]


class AtsReport(BaseModel):
    """Output of the ATS Optimization agent."""

    ats_score: int
    matched_keywords: list[str]
    missing_keywords: list[str]
    formatting_suggestions: list[str]
    role_alignment: str


class ResumeDraft(BaseModel):
    """Output of the Resume Writer."""

    professional_summary: str
    experience_bullets: list[str]
    skills_section: list[str]
    project_descriptions: list[str]


class ReviewReport(BaseModel):
    """Output of the Reviewer."""

    professionalism_score: int
    hard_failures: list[str]
    suggestions: list[str]
    is_acceptable: bool


class TokenUsage(BaseModel):
    """Tokens spent by one agent, used by the Phase 8 cost report."""

    input_tokens: int
    output_tokens: int
    total_tokens: int


class GenerateRequest(BaseModel):
    """Body of POST /api/v1/resume/generate."""

    profile: ProfileInput
    job_description: str = Field(min_length=50, max_length=6000)


class GenerateResponse(BaseModel):
    """Structured result returned to the caller."""

    analysis: ProfileAnalysis
    ats: AtsReport
    resume: ResumeDraft
    review: ReviewReport
    review_passed: bool
    rewrite_count: int
    warnings: list[str]
    timings_ms: dict[str, float]
    usage: dict[str, TokenUsage]
    request_id: str
