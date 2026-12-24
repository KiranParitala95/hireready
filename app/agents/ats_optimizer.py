from app.agents.llm import AgentResult, StructuredModel
from app.agents.models import AtsReport, ProfileAnalysis, ProfileInput
from app.agents.prompts import ATS_SYSTEM
from app.core.guardrails import as_data


async def optimize_for_ats(
    profile: ProfileInput,
    job_description: str,
    analysis: ProfileAnalysis,
    model: StructuredModel,
) -> AgentResult:
    """Scores the profile against the job description and finds missing keywords."""
    user_prompt = (
        "Candidate profile:\n"
        + as_data("profile", profile.model_dump_json(indent=2))
        + f"\n\nRecruiter assessment:\n{analysis.model_dump_json(indent=2)}\n\n"
        + "Job description:\n"
        + as_data("job_description", job_description)
    )
    return await model.call(AtsReport, ATS_SYSTEM, user_prompt)
