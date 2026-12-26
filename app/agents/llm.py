"""One wrapper around langchain-groq, shared by all four agents.

Every call asks Groq for JSON that matches the agent's Pydantic schema, in
strict mode, and records the tokens spent so Phase 8 can report cost.
"""

from dataclasses import dataclass

import groq
from langchain_groq import ChatGroq
from pydantic import BaseModel

from app.core.config import settings

# Output ceilings per agent, in tokens. These are reasoning models, so their
# thinking tokens count here too: a ceiling that is too low makes Groq return
# 400 json_validate_failed, "max completion tokens reached". Each agent has its
# own 8K per minute, so these fit with room to spare.
# Groq also enforces an output-tokens-per-minute budget that is not shown in the
# dashboard table: 1000 for qwen/qwen3.8-27b. A ceiling above it is refused with
# 429 before anything is generated, so these stay at or below that.
MAX_TOKENS = {
    "analyzer": 1000,
    "ats": 1000,
    # The Writer needs more room than the rest: a rewrite prompt also carries
    # the previous draft and the review, and reasoning tokens come out of the
    # same ceiling. At 1000 the rewrite failed live with json_validate_failed,
    # "max completion tokens reached". Probed on 25 Dec 2026: this account
    # accepts at least 2000 for openai/gpt-oss-120b.
    "writer": 1800,
    "reviewer": 900,
    "rag": 1000,
}

# How much hidden reasoning each agent may do before answering. Extraction and
# scoring need little; writing benefits from more.
REASONING_EFFORT = {
    "analyzer": "low",
    "ats": "low",
    "writer": "medium",
    "reviewer": "low",
    "rag": "low",
}

# The Writer needs some freedom of phrasing, the others should stay literal.
TEMPERATURE = {
    "analyzer": 0.1,
    "ats": 0.1,
    "writer": 0.4,
    "reviewer": 0.1,
    "rag": 0.1,
}

MAX_ATTEMPTS = 2

# The Groq client retries on its own as well. Kept at one so the worst case is
# predictable: at most two attempts here, each retried once inside the client.
SDK_RETRIES = 1


class ModelOutputError(RuntimeError):
    """Raised when the model fails twice to return output matching the schema."""


class ModelBusyError(RuntimeError):
    """Raised when Groq is rate limiting us, timing out or unreachable."""


class ModelUnavailableError(RuntimeError):
    """Raised when Groq rejects the request or fails for any other reason."""


class WorkflowTimeoutError(RuntimeError):
    """Raised when the whole four-agent run exceeds its time budget."""


# Groq errors that mean "try again shortly" rather than "this request is wrong".
BUSY_ERRORS = (
    groq.RateLimitError,
    groq.APITimeoutError,
    groq.APIConnectionError,
    groq.InternalServerError,
)


@dataclass(frozen=True)
class AgentResult:
    """One agent's validated output, with the tokens it cost."""

    output: BaseModel
    input_tokens: int
    output_tokens: int

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class StructuredModel:
    """Calls one Groq model and returns a validated Pydantic object."""

    def __init__(self, agent: str) -> None:
        self.agent = agent
        self._llm = ChatGroq(
            model=settings.groq_model_for(agent),
            api_key=settings.groq_key_for(agent),
            temperature=TEMPERATURE[agent],
            max_tokens=MAX_TOKENS[agent],
            reasoning_effort=REASONING_EFFORT[agent],
            # "timeout" is the alias of ChatGroq's request_timeout field.
            timeout=settings.groq_timeout_seconds,
            max_retries=SDK_RETRIES,
        )

    async def call(
        self, schema: type[BaseModel], system_prompt: str, user_prompt: str
    ) -> AgentResult:
        runnable = self._llm.with_structured_output(
            schema, method="json_schema", strict=True, include_raw=True
        )
        messages = [("system", system_prompt), ("human", user_prompt)]

        last_error: Exception | None = None
        for _ in range(MAX_ATTEMPTS):
            try:
                result = await runnable.ainvoke(messages)
            except BUSY_ERRORS as exc:
                raise ModelBusyError(
                    f"{self.agent}: Groq is unavailable or rate limited ({exc})"
                ) from exc
            except groq.GroqError as exc:
                raise ModelUnavailableError(
                    f"{self.agent}: Groq rejected the request ({exc})"
                ) from exc
            parsed = result.get("parsed")
            if parsed is not None:
                usage = getattr(result.get("raw"), "usage_metadata", None) or {}
                return AgentResult(
                    output=parsed,
                    input_tokens=usage.get("input_tokens", 0),
                    output_tokens=usage.get("output_tokens", 0),
                )
            last_error = result.get("parsing_error")

        raise ModelOutputError(
            f"{self.agent} returned output that did not match its schema"
        ) from last_error


@dataclass(frozen=True)
class AgentModels:
    """The four model clients, so tests can inject fakes."""

    analyzer: StructuredModel
    ats: StructuredModel
    writer: StructuredModel
    reviewer: StructuredModel

    @classmethod
    def from_settings(cls) -> "AgentModels":
        return cls(
            analyzer=StructuredModel("analyzer"),
            ats=StructuredModel("ats"),
            writer=StructuredModel("writer"),
            reviewer=StructuredModel("reviewer"),
        )
