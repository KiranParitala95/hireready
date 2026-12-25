"""The LangGraph workflow: state, the four nodes, the order and the rewrite loop.

LangGraph is used only to hold the shared state, run the agents in order and
decide whether one rewrite is needed. Each agent is an ordinary async function.
"""

import asyncio
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.ats_optimizer import optimize_for_ats
from app.agents.grounding import check_draft
from app.agents.llm import AgentModels, AgentResult, WorkflowTimeoutError
from app.agents.models import (
    AtsReport,
    GenerateRequest,
    GenerateResponse,
    ProfileAnalysis,
    ProfileInput,
    ResumeDraft,
    ReviewReport,
    TokenUsage,
)
from app.agents.profile_analyzer import analyze_profile
from app.agents.resume_writer import write_resume
from app.agents.reviewer import review_resume
from app.core import metrics
from app.core.config import settings


class GraphState(TypedDict):
    profile: ProfileInput
    job_description: str
    analysis: ProfileAnalysis | None
    ats: AtsReport | None
    resume: ResumeDraft | None
    review: ReviewReport | None
    grounding: list[str]
    rewrite_count: int
    timings_ms: dict[str, float]
    usage: dict[str, TokenUsage]


def _record(
    state: GraphState, name: str, result: AgentResult, started: float
) -> dict:
    """Adds this agent's duration and token usage to the state."""
    return {
        "timings_ms": {
            **state["timings_ms"],
            name: round((time.perf_counter() - started) * 1000, 2),
        },
        "usage": {
            **state["usage"],
            name: TokenUsage(
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                total_tokens=result.total_tokens,
            ),
        },
    }


def needs_rewrite(state: GraphState) -> str:
    """Decides whether the Writer runs again. One rewrite at most."""
    if state["rewrite_count"] >= 1:
        return "finish"
    review = state["review"]
    if review is None:
        return "finish"
    if state["grounding"]:
        return "rewrite"
    if review.hard_failures:
        return "rewrite"
    if review.professionalism_score < settings.review_score_threshold:
        return "rewrite"
    return "finish"


def build_graph(models: AgentModels):
    """Compiles the workflow around the given model clients."""

    async def node_analyze(state: GraphState) -> dict:
        started = time.perf_counter()
        result = await analyze_profile(state["profile"], models.analyzer)
        return {"analysis": result.output, **_record(state, "analyzer", result, started)}

    async def node_ats(state: GraphState) -> dict:
        started = time.perf_counter()
        result = await optimize_for_ats(
            state["profile"],
            state["job_description"],
            state["analysis"],
            models.ats,
        )
        return {"ats": result.output, **_record(state, "ats", result, started)}

    async def node_write(state: GraphState) -> dict:
        started = time.perf_counter()
        is_rewrite = state["review"] is not None
        result = await write_resume(
            state["profile"],
            state["job_description"],
            state["analysis"],
            state["ats"],
            models.writer,
            previous_draft=state["resume"] if is_rewrite else None,
            review=state["review"] if is_rewrite else None,
        )
        name = "writer_rewrite" if is_rewrite else "writer"
        draft = result.output
        return {
            "resume": draft,
            # Free, deterministic check for invented skills and numbers.
            "grounding": check_draft(draft, state["profile"], state["analysis"]),
            "rewrite_count": state["rewrite_count"] + (1 if is_rewrite else 0),
            **_record(state, name, result, started),
        }

    async def node_review(state: GraphState) -> dict:
        started = time.perf_counter()
        result = await review_resume(
            state["resume"],
            state["profile"],
            state["job_description"],
            models.reviewer,
            grounding_findings=state["grounding"],
        )
        name = "reviewer_2" if state["rewrite_count"] else "reviewer"
        return {"review": result.output, **_record(state, name, result, started)}

    graph = StateGraph(GraphState)
    graph.add_node("analyze_profile", node_analyze)
    graph.add_node("optimize_ats", node_ats)
    graph.add_node("write_resume", node_write)
    graph.add_node("review_resume", node_review)

    graph.add_edge(START, "analyze_profile")
    graph.add_edge("analyze_profile", "optimize_ats")
    graph.add_edge("optimize_ats", "write_resume")
    graph.add_edge("write_resume", "review_resume")
    graph.add_conditional_edges(
        "review_resume",
        needs_rewrite,
        {"rewrite": "write_resume", "finish": END},
    )
    return graph.compile()


# ponytail: one compiled graph for the real models, built on first use.
# Compilation is cheap but pointless to repeat per request.
_default_graph = None


def _default() -> object:
    global _default_graph
    if _default_graph is None:
        _default_graph = build_graph(AgentModels.from_settings())
    return _default_graph


def _warnings_from(review: ReviewReport, passed: bool) -> list[str]:
    if passed:
        return []
    warnings = list(review.hard_failures)
    if review.professionalism_score < settings.review_score_threshold:
        warnings.append(
            f"professionalism score {review.professionalism_score} is below the "
            f"required {settings.review_score_threshold}"
        )
    return warnings


async def run_workflow(
    request: GenerateRequest,
    request_id: str,
    models: AgentModels | None = None,
) -> GenerateResponse:
    """Runs the four agents and returns the combined, validated result."""
    graph = build_graph(models) if models is not None else _default()
    initial = {
        "profile": request.profile,
        "job_description": request.job_description,
        "analysis": None,
        "ats": None,
        "resume": None,
        "review": None,
        "grounding": [],
        "rewrite_count": 0,
        "timings_ms": {},
        "usage": {},
    }
    try:
        final = await asyncio.wait_for(
            graph.ainvoke(initial), timeout=settings.workflow_timeout_seconds
        )
    except TimeoutError as exc:
        raise WorkflowTimeoutError(
            f"workflow exceeded {settings.workflow_timeout_seconds} seconds"
        ) from exc

    review: ReviewReport = final["review"]
    findings: list[str] = final["grounding"]
    reviewer_passed = (
        not review.hard_failures
        and review.professionalism_score >= settings.review_score_threshold
    )
    # A draft is clean only when the Reviewer and our own check both agree.
    passed = reviewer_passed and not findings

    metrics.record_workflow("generations")
    metrics.record_workflow("rewrites", final["rewrite_count"])
    metrics.record_workflow("grounding_findings", len(findings))
    metrics.record_workflow("reviews_failed", 0 if passed else 1)
    for agent, usage in final["usage"].items():
        metrics.record_tokens(agent, usage.input_tokens, usage.output_tokens)

    return GenerateResponse(
        analysis=final["analysis"],
        ats=final["ats"],
        resume=final["resume"],
        review=review,
        review_passed=passed,
        rewrite_count=final["rewrite_count"],
        grounding_findings=findings,
        warnings=_warnings_from(review, reviewer_passed) + findings,
        timings_ms=final["timings_ms"],
        usage=final["usage"],
        request_id=request_id,
    )
