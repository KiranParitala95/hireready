"""Pydantic models for every agent input and output.

Agent outputs are sent to Groq as a JSON schema in strict mode, which requires
every field to be present. Optional values are therefore declared as a union
with None rather than being left out.
"""

from typing import Annotated, ClassVar

from pydantic import BaseModel, Field, StringConstraints


# Each entry is capped as well as each list, so one huge string cannot be used
# to inflate the prompt, exhaust the daily Groq quota or slow the service.
Skill = Annotated[str, StringConstraints(min_length=1, max_length=200)]
Certification = Annotated[str, StringConstraints(min_length=1, max_length=200)]
EducationLine = Annotated[str, StringConstraints(min_length=1, max_length=500)]
ExperienceLine = Annotated[str, StringConstraints(min_length=1, max_length=1000)]
ProjectLine = Annotated[str, StringConstraints(min_length=1, max_length=1000)]


class ProfileInput(BaseModel):
    """The candidate details supplied by the caller."""

    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    skills: list[Skill] = Field(min_length=1, max_length=100)
    experience: list[ExperienceLine] = Field(default_factory=list, max_length=30)
    education: list[EducationLine] = Field(default_factory=list, max_length=15)
    projects: list[ProjectLine] = Field(default_factory=list, max_length=20)
    certifications: list[Certification] = Field(default_factory=list, max_length=20)

    # Contact details reach no agent, so they are left out of every prompt and
    # never leave this server. Data minimisation, not masking.
    CONTACT_FIELDS: ClassVar[set[str]] = {"name", "email", "phone"}

    def for_model(self) -> str:
        """The profile as JSON for a prompt, without the contact details."""
        return self.model_dump_json(exclude=self.CONTACT_FIELDS, indent=2)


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
    grounding_findings: list[str] = Field(
        default_factory=list,
        description="Unsupported skills or numbers still present after the rewrite",
    )
    warnings: list[str]
    timings_ms: dict[str, float]
    usage: dict[str, TokenUsage]
    request_id: str
