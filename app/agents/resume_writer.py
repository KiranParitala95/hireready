from app.agents.llm import AgentResult, StructuredModel
from app.agents.models import (
    AtsReport,
    ProfileAnalysis,
    ProfileInput,
    ResumeDraft,
    ReviewReport,
)
from app.agents.prompts import WRITER_SYSTEM


async def write_resume(
    profile: ProfileInput,
    job_description: str,
    analysis: ProfileAnalysis,
    ats: AtsReport,
    model: StructuredModel,
    previous_draft: ResumeDraft | None = None,
    review: ReviewReport | None = None,
) -> AgentResult:
    """Writes the resume content, or rewrites it when the Reviewer rejected a draft."""
    parts = [
        f"Candidate profile:\n{profile.model_dump_json(indent=2)}",
        f"Recruiter assessment:\n{analysis.model_dump_json(indent=2)}",
        f"ATS report:\n{ats.model_dump_json(indent=2)}",
        f"Job description:\n{job_description}",
    ]
    if previous_draft is not None and review is not None:
        parts.append(f"Previous draft:\n{previous_draft.model_dump_json(indent=2)}")
        parts.append(
            "Reviewer rejected that draft. Correct every failure listed here and "
            f"change nothing else:\n{review.model_dump_json(indent=2)}"
        )
    return await model.call(ResumeDraft, WRITER_SYSTEM, "\n\n".join(parts))
