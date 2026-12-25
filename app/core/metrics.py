"""In-memory counters for monitoring.

Numbers only: no request content and no personal data are ever recorded.

Honest limits. The counters live in this process, so they reset when the
server restarts, and several workers would each keep their own. That is
enough for this service and needs no second server to run.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from app.core.config import settings

# Durations kept per endpoint for the percentiles. A fixed window keeps the
# memory bounded however long the service runs.
WINDOW_SIZE = 200

VERSION = "0.5.0"

# Reported as zero until they happen, so the shape of the response never
# changes and a dashboard never has to handle a missing key.
KNOWN_GUARDRAILS = (
    "injection_refused",
    "rate_limited",
    "body_too_large",
    "chunk_cap_refused",
    "workflow_timeout",
)
KNOWN_WORKFLOW = ("generations", "rewrites", "grounding_findings", "reviews_failed")

_lock = Lock()
_started_at = time.time()
_requests: dict[str, dict[str, int]] = defaultdict(
    lambda: {"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0}
)
_durations: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=WINDOW_SIZE))
_guardrails: dict[str, int] = defaultdict(int)
_workflow: dict[str, int] = defaultdict(int)
_tokens: dict[str, dict[str, int]] = defaultdict(lambda: {"input": 0, "output": 0})


def record_request(endpoint: str, status_code: int, duration_ms: float) -> None:
    """One finished request: its status class and how long it took."""
    bucket = f"{status_code // 100}xx"
    with _lock:
        counts = _requests[endpoint]
        counts[bucket] = counts.get(bucket, 0) + 1
        _durations[endpoint].append(duration_ms)


def record_guardrail(name: str) -> None:
    """A refusal by a guardrail, such as an injection attempt or a rate limit."""
    with _lock:
        _guardrails[name] += 1


def record_workflow(name: str, amount: int = 1) -> None:
    """A workflow event: a generation, a rewrite, a finding, a failed review."""
    if amount:
        with _lock:
            _workflow[name] += amount


def record_tokens(agent: str, input_tokens: int, output_tokens: int) -> None:
    """Tokens spent by one agent. A rewrite counts towards the same agent."""
    base = agent.split("_")[0]
    with _lock:
        _tokens[base]["input"] += input_tokens
        _tokens[base]["output"] += output_tokens


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile of an already sorted list."""
    if not values:
        return 0.0
    index = min(int(round(fraction * (len(values) - 1))), len(values) - 1)
    return round(values[index], 2)


def _latency(samples: deque[float]) -> dict[str, float]:
    values = sorted(samples)
    return {
        "count": len(values),
        "avg": round(sum(values) / len(values), 2),
        "p50": percentile(values, 0.50),
        "p95": percentile(values, 0.95),
        "max": round(values[-1], 2),
    }


def snapshot() -> dict:
    """Everything counted so far, ready to be returned as JSON."""
    with _lock:
        requests = {endpoint: dict(counts) for endpoint, counts in _requests.items()}
        latency = {
            endpoint: _latency(samples)
            for endpoint, samples in _durations.items()
            if samples
        }
        guardrails = {name: _guardrails.get(name, 0) for name in KNOWN_GUARDRAILS}
        workflow = {name: _workflow.get(name, 0) for name in KNOWN_WORKFLOW}
        tokens = {agent: dict(counts) for agent, counts in _tokens.items()}

    total_requests = sum(sum(counts.values()) for counts in requests.values())
    total_tokens = sum(
        counts["input"] + counts["output"] for counts in tokens.values()
    )
    return {
        "service": {
            "version": VERSION,
            "environment": settings.environment,
            "uptime_seconds": round(time.time() - _started_at),
        },
        "requests": {"total": total_requests, "by_endpoint": requests},
        "latency_ms": latency,
        "guardrails": guardrails,
        "workflow": workflow,
        "tokens": {**tokens, "total": total_tokens},
    }


def reset() -> None:
    """Clears every counter. Used by the tests, not exposed by the API."""
    with _lock:
        _requests.clear()
        _durations.clear()
        _guardrails.clear()
        _workflow.clear()
        _tokens.clear()
