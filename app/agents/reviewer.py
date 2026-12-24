from app.agents.llm import AgentResult, StructuredModel
from app.agents.models import ProfileInput, ResumeDraft, ReviewReport
from app.agents.prompts import REVIEWER_SYSTEM
from app.core.guardrails import as_data


async def review_resume(
    resume: ResumeDraft,
    profile: ProfileInput,
    job_description: str,
    model: StructuredModel,
) -> AgentResult:
    """Checks the draft for grammar, consistency, structure and invented claims."""
    user_prompt = (
        f"Resume content to review:\n{resume.model_dump_json(indent=2)}\n\n"
        + "Candidate profile, the only allowed source of facts:\n"
        + as_data("profile", profile.model_dump_json(indent=2))
        + "\n\nJob description:\n"
        + as_data("job_description", job_description)
    )
    return await model.call(ReviewReport, REVIEWER_SYSTEM, user_prompt)
