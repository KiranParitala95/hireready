"""Each agent in isolation, with a fake model.

asyncio.run is used directly so the project needs no pytest-asyncio dependency.
"""

import asyncio

from app.agents.ats_optimizer import optimize_for_ats
from app.agents.models import AtsReport, ProfileAnalysis, ResumeDraft, ReviewReport
from app.agents.profile_analyzer import analyze_profile
from app.agents.resume_writer import write_resume
from app.agents.reviewer import review_resume
from tests.conftest import (
    FakeModel,
    sample_analysis,
    sample_ats,
    sample_job_description,
    sample_profile,
    sample_resume,
    sample_review,
)


def test_analyzer_returns_profile_analysis():
    model = FakeModel(sample_analysis())
    result = asyncio.run(analyze_profile(sample_profile(), model))

    assert isinstance(result.output, ProfileAnalysis)
    assert result.total_tokens == 150
    # The skills reach the model, the contact details do not.
    assert "FastAPI" in model.calls[0][1]
    assert "Kiran Paritala" not in model.calls[0][1]


def test_ats_sees_the_job_description():
    model = FakeModel(sample_ats())
    result = asyncio.run(
        optimize_for_ats(
            sample_profile(), sample_job_description(), sample_analysis(), model
        )
    )

    assert isinstance(result.output, AtsReport)
    assert "Docker" in model.calls[0][1]


def test_writer_reads_the_job_description():
    model = FakeModel(sample_resume())
    result = asyncio.run(
        write_resume(
            sample_profile(),
            sample_job_description(),
            sample_analysis(),
            sample_ats(),
            model,
        )
    )

    assert isinstance(result.output, ResumeDraft)
    prompt = model.calls[0][1]
    assert "backend engineer" in prompt
    assert "Previous draft" not in prompt


def test_writer_receives_feedback_when_rewriting():
    model = FakeModel(sample_resume("Corrected summary."))
    asyncio.run(
        write_resume(
            sample_profile(),
            sample_job_description(),
            sample_analysis(),
            sample_ats(),
            model,
            previous_draft=sample_resume(),
            review=sample_review(
                score=4, hard_failures=["summary has a grammar error"]
            ),
        )
    )

    prompt = model.calls[0][1]
    assert "Previous draft" in prompt
    assert "summary has a grammar error" in prompt


def test_reviewer_returns_review_report():
    model = FakeModel(sample_review())
    result = asyncio.run(
        review_resume(
            sample_resume(), sample_profile(), sample_job_description(), model
        )
    )

    assert isinstance(result.output, ReviewReport)
    assert result.output.professionalism_score == 9
