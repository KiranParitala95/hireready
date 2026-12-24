"""The deterministic invented fact check, and its effect on the rewrite loop."""

import asyncio

from app.agents.graph import run_workflow
from app.agents.grounding import check_draft
from app.agents.llm import AgentModels
from app.agents.models import GenerateRequest, ResumeDraft
from tests.conftest import (
    FakeModel,
    sample_analysis,
    sample_ats,
    sample_job_description,
    sample_profile,
    sample_resume,
    sample_review,
)


def draft(**changes) -> ResumeDraft:
    base = sample_resume().model_dump()
    base.update(changes)
    return ResumeDraft(**base)


# Check A: skills


def test_skill_not_in_the_profile_is_flagged():
    findings = check_draft(
        draft(skills_section=["Python", "Kubernetes"]),
        sample_profile(),
        sample_analysis(),
    )

    assert len(findings) == 1
    assert "Kubernetes" in findings[0]


def test_shortened_spelling_of_a_real_skill_is_accepted():
    # The profile says PostgreSQL and CI/CD; the draft shortens both.
    profile = sample_profile()
    profile.skills = ["Python", "PostgreSQL", "CI/CD"]

    findings = check_draft(
        draft(skills_section=["Postgres", "CICD"]), profile, sample_analysis()
    )

    assert findings == []


def test_a_skill_mentioned_only_in_experience_is_accepted():
    profile = sample_profile()
    profile.experience = ["Backend developer who ran Docker in production, 2024"]

    findings = check_draft(
        draft(skills_section=["Docker"], experience_bullets=["Ran Docker in production."]),
        profile,
        sample_analysis(),
    )

    assert findings == []


# Check B: numbers


def test_invented_number_is_flagged():
    findings = check_draft(
        draft(professional_summary="Backend engineer with roughly three years."),
        sample_profile(),
        sample_analysis(),
    )

    assert len(findings) == 1
    assert "three" in findings[0]
    assert "professional_summary" in findings[0]


def test_number_taken_from_the_profile_is_accepted():
    findings = check_draft(
        draft(experience_bullets=["Built REST APIs serving 12 endpoints in 2024."]),
        sample_profile(),
        sample_analysis(),
    )

    assert findings == []


def test_years_from_the_analysis_are_accepted():
    # The analysis reports 2.0 years, the summary writes it as a word.
    findings = check_draft(
        draft(professional_summary="Backend engineer with two years of experience."),
        sample_profile(),
        sample_analysis(),
    )

    assert findings == []


def test_years_claim_is_judged_against_the_analysis_not_any_number():
    # The profile mentions "12 endpoints", so a plain number check would let
    # "12 years" through. The years claim is checked against the analysis, 2.0.
    findings = check_draft(
        draft(professional_summary="Backend engineer with 12 years of experience."),
        sample_profile(),
        sample_analysis(),
    )

    assert len(findings) == 1
    assert "12 years" in findings[0]
    assert "2.0 years" in findings[0]


def test_rounded_years_claim_is_accepted():
    analysis = sample_analysis()
    analysis.years_experience = 2.4

    findings = check_draft(
        draft(professional_summary="Backend engineer with two years of experience."),
        sample_profile(),
        analysis,
    )

    assert findings == []


def test_clean_draft_produces_no_findings():
    assert check_draft(sample_resume(), sample_profile(), sample_analysis()) == []


# The effect on the workflow


def run(models: AgentModels):
    request = GenerateRequest(
        profile=sample_profile(), job_description=sample_job_description()
    )
    return asyncio.run(run_workflow(request, "req-1234", models=models))


def build_models(first_draft: ResumeDraft, second_draft: ResumeDraft) -> AgentModels:
    """The Reviewer is happy both times, so only our own check can trigger a rewrite."""
    return AgentModels(
        analyzer=FakeModel(sample_analysis()),
        ats=FakeModel(sample_ats()),
        writer=FakeModel(first_draft, second_draft),
        reviewer=FakeModel(sample_review(score=10)),
    )


def test_finding_triggers_exactly_one_rewrite_even_when_the_reviewer_is_happy():
    bad = draft(professional_summary="Backend engineer with roughly three years.")
    models = build_models(bad, sample_resume())

    response = run(models)

    assert response.rewrite_count == 1
    assert response.grounding_findings == []
    assert response.review_passed is True
    assert response.warnings == []


def test_finding_that_survives_the_rewrite_is_returned_as_a_warning():
    bad = draft(skills_section=["Python", "Kubernetes"])
    models = build_models(bad, bad)

    response = run(models)

    assert response.rewrite_count == 1
    assert len(response.grounding_findings) == 1
    assert "Kubernetes" in response.grounding_findings[0]
    assert response.review_passed is False
    assert response.grounding_findings[0] in response.warnings
    assert response.resume is not None


def test_findings_are_passed_to_the_reviewer_as_hard_failures():
    bad = draft(skills_section=["Python", "Kubernetes"])
    reviewer = FakeModel(sample_review(score=10))
    models = AgentModels(
        analyzer=FakeModel(sample_analysis()),
        ats=FakeModel(sample_ats()),
        writer=FakeModel(bad, sample_resume()),
        reviewer=reviewer,
    )

    run(models)

    _, first_review_prompt = reviewer.calls[0]
    assert "Automated checks already found these defects" in first_review_prompt
    assert "Kubernetes" in first_review_prompt
