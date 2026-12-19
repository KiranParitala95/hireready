"""The LangGraph workflow: order, the rewrite loop and what is recorded."""

import asyncio

from app.agents.graph import run_workflow
from app.agents.llm import AgentModels
from app.agents.models import GenerateRequest
from app.core.config import settings
from tests.conftest import (
    FakeModel,
    sample_analysis,
    sample_ats,
    sample_job_description,
    sample_profile,
    sample_resume,
    sample_review,
)


def build_request() -> GenerateRequest:
    return GenerateRequest(
        profile=sample_profile(), job_description=sample_job_description()
    )


def build_models(*reviews) -> tuple[AgentModels, FakeModel, FakeModel]:
    """Four fake agents. The Reviewer returns the given reviews in order."""
    writer = FakeModel(sample_resume(), sample_resume("Rewritten summary."))
    reviewer = FakeModel(*reviews)
    models = AgentModels(
        analyzer=FakeModel(sample_analysis()),
        ats=FakeModel(sample_ats()),
        writer=writer,
        reviewer=reviewer,
    )
    return models, writer, reviewer


def run(models: AgentModels):
    return asyncio.run(run_workflow(build_request(), "req-1234", models=models))


def test_good_review_runs_no_rewrite():
    models, writer, reviewer = build_models(sample_review(score=9))
    response = run(models)

    assert response.rewrite_count == 0
    assert writer.call_count == 1
    assert reviewer.call_count == 1
    assert response.review_passed is True
    assert response.warnings == []


def test_failed_review_triggers_exactly_one_rewrite():
    models, writer, reviewer = build_models(
        sample_review(score=4), sample_review(score=9)
    )
    response = run(models)

    assert response.rewrite_count == 1
    assert writer.call_count == 2
    assert reviewer.call_count == 2
    assert response.review_passed is True
    assert response.resume.professional_summary == "Rewritten summary."


def test_second_failed_review_returns_resume_with_warnings():
    models, writer, reviewer = build_models(
        sample_review(score=4, hard_failures=["grammar error in summary"]),
        sample_review(score=5, hard_failures=["grammar error in summary"]),
    )
    response = run(models)

    assert response.rewrite_count == 1
    assert writer.call_count == 2
    assert reviewer.call_count == 2
    assert response.review_passed is False
    assert "grammar error in summary" in response.warnings
    assert response.resume is not None


def test_hard_failure_triggers_rewrite_despite_high_score():
    models, writer, _ = build_models(
        sample_review(score=10, hard_failures=["missing skills section"]),
        sample_review(score=10),
    )
    response = run(models)

    assert response.rewrite_count == 1
    assert writer.call_count == 2
    assert response.review_passed is True


def test_threshold_comes_from_settings(monkeypatch):
    monkeypatch.setattr(settings, "review_score_threshold", 3)
    models, writer, _ = build_models(sample_review(score=5))
    response = run(models)

    assert response.rewrite_count == 0
    assert writer.call_count == 1
    assert response.review_passed is True


def test_usage_and_timings_recorded_for_every_agent():
    models, _, _ = build_models(sample_review(score=9))
    response = run(models)

    assert set(response.usage) == {"analyzer", "ats", "writer", "reviewer"}
    assert all(u.total_tokens == 150 for u in response.usage.values())
    assert set(response.timings_ms) == {"analyzer", "ats", "writer", "reviewer"}


def test_rewrite_is_recorded_separately_in_usage():
    models, _, _ = build_models(sample_review(score=4), sample_review(score=9))
    response = run(models)

    assert "writer_rewrite" in response.usage
    assert "reviewer_2" in response.usage
