from app.agents.llm import AgentResult, StructuredModel
from app.agents.models import ProfileInput, ResumeDraft, ReviewReport
from app.agents.prompts import REVIEWER_SYSTEM


async def review_resume(
    resume: ResumeDraft,
    profile: ProfileInput,
    job_description: str,
    model: StructuredModel,
) -> AgentResult:
    """Checks the draft for grammar, consistency, structure and invented claims."""
    user_prompt = (
        f"Resume content to review:\n{resume.model_dump_json(indent=2)}\n\n"
        f"Candidate profile, the only allowed source of facts:\n"
        f"{profile.model_dump_json(indent=2)}\n\n"
        f"Job description:\n{job_description}"
    )
    return await model.call(ReviewReport, REVIEWER_SYSTEM, user_prompt)
