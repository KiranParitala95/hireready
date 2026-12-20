"""The shared model wrapper: retry, token counting and Groq error mapping.

A stub replaces the LangChain runnable, so nothing reaches Groq.
"""

import asyncio
from types import SimpleNamespace

import groq
import httpx
import pytest

from app.agents.llm import (
    ModelBusyError,
    ModelOutputError,
    ModelUnavailableError,
    StructuredModel,
)
from app.agents.models import ProfileAnalysis
from tests.conftest import sample_analysis


class StubRunnable:
    """Returns prepared results, or raises, once per call."""

    def __init__(self, *results) -> None:
        self.results = list(results)
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1
        result = self.results[min(self.calls - 1, len(self.results) - 1)]
        if isinstance(result, Exception):
            raise result
        return result


class StubLLM:
    def __init__(self, runnable: StubRunnable) -> None:
        self.runnable = runnable
        self.kwargs: dict = {}

    def with_structured_output(self, schema, **kwargs):
        self.kwargs = {"schema": schema, **kwargs}
        return self.runnable


def good_result(input_tokens: int = 120, output_tokens: int = 30) -> dict:
    return {
        "parsed": sample_analysis(),
        "raw": SimpleNamespace(
            usage_metadata={
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
            }
        ),
        "parsing_error": None,
    }


def bad_result() -> dict:
    return {
        "parsed": None,
        "raw": SimpleNamespace(usage_metadata=None),
        "parsing_error": ValueError("not valid against the schema"),
    }


def model_with(*results) -> tuple[StructuredModel, StubRunnable]:
    runnable = StubRunnable(*results)
    model = StructuredModel("analyzer")
    model._llm = StubLLM(runnable)
    return model, runnable


def call(model: StructuredModel):
    return asyncio.run(model.call(ProfileAnalysis, "system", "user"))


def test_good_response_returns_output_and_token_counts():
    model, runnable = model_with(good_result())
    result = call(model)

    assert isinstance(result.output, ProfileAnalysis)
    assert result.input_tokens == 120
    assert result.output_tokens == 30
    assert result.total_tokens == 150
    assert runnable.calls == 1


def test_strict_json_schema_mode_is_requested():
    model, _ = model_with(good_result())
    call(model)

    assert model._llm.kwargs["method"] == "json_schema"
    assert model._llm.kwargs["strict"] is True
    assert model._llm.kwargs["include_raw"] is True


def test_bad_json_is_retried_once_and_then_succeeds():
    model, runnable = model_with(bad_result(), good_result())
    result = call(model)

    assert runnable.calls == 2
    assert isinstance(result.output, ProfileAnalysis)


def test_two_bad_responses_raise_model_output_error():
    model, runnable = model_with(bad_result(), bad_result())

    with pytest.raises(ModelOutputError) as raised:
        call(model)

    assert runnable.calls == 2
    assert "analyzer" in str(raised.value)


def test_missing_usage_metadata_counts_as_zero():
    result_without_usage = {
        "parsed": sample_analysis(),
        "raw": SimpleNamespace(usage_metadata=None),
        "parsing_error": None,
    }
    model, _ = model_with(result_without_usage)
    result = call(model)

    assert result.total_tokens == 0


def test_groq_connection_failure_becomes_model_busy_error():
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    model, runnable = model_with(groq.APIConnectionError(message="down", request=request))

    with pytest.raises(ModelBusyError):
        call(model)

    assert runnable.calls == 1


def test_groq_timeout_becomes_model_busy_error():
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    model, _ = model_with(groq.APITimeoutError(request=request))

    with pytest.raises(ModelBusyError):
        call(model)


def test_other_groq_error_becomes_model_unavailable_error():
    model, _ = model_with(groq.GroqError("schema rejected"))

    with pytest.raises(ModelUnavailableError):
        call(model)
