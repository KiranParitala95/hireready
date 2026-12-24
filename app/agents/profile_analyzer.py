from app.agents.llm import AgentResult, StructuredModel
from app.agents.models import ProfileAnalysis, ProfileInput
from app.agents.prompts import ANALYZER_SYSTEM
from app.core.guardrails import as_data


async def analyze_profile(profile: ProfileInput, model: StructuredModel) -> AgentResult:
    """Reads the candidate profile and reports level, domain and strengths."""
    user_prompt = "Candidate profile:\n" + as_data(
        "profile", profile.model_dump_json(indent=2)
    )
    return await model.call(ProfileAnalysis, ANALYZER_SYSTEM, user_prompt)
