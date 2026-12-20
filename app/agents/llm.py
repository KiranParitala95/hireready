"""One wrapper around langchain-groq, shared by all four agents.

Every call asks Groq for JSON that matches the agent's Pydantic schema, in
strict mode, and records the tokens spent so Phase 8 can report cost.
"""

from dataclasses import dataclass

import groq
from langchain_groq import ChatGroq
from pydantic import BaseModel

from app.core.config import settings

# Output ceilings per agent, in tokens. Groq allows 8K tokens per minute per
# model, so an unbounded reasoning chain could consume a whole minute's budget.
MAX_TOKENS = {
    "analyzer": 800,
    "ats": 1000,
    "writer": 2000,
    "reviewer": 800,
}

# The Writer needs some freedom of phrasing, the others should stay literal.
TEMPERATURE = {
    "analyzer": 0.1,
    "ats": 0.1,
    "writer": 0.4,
    "reviewer": 0.1,
}

MAX_ATTEMPTS = 2


class ModelOutputError(RuntimeError):
    """Raised when the model fails twice to return output matching the schema."""


class ModelBusyError(RuntimeError):
    """Raised when Groq is rate limiting us, timing out or unreachable."""


class ModelUnavailableError(RuntimeError):
    """Raised when Groq rejects the request or fails for any other reason."""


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
