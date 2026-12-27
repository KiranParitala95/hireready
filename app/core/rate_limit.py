import time

# Raised from 20 on 26 Dec 2026. A four-tab UI redraws on every interaction, so
# 20 was reached after six questions. Phase 8 sets this from measured traffic.
RATE_LIMIT_PER_MINUTE = 60
WINDOW_SECONDS = 60
MAX_TRACKED_CLIENTS = 1000


class FixedWindowLimiter:
    """Counts requests per client inside a fixed time window.

    ponytail: in-memory, so each worker process counts on its own. Move the
    counters to Redis only if the service is ever run with more than one worker.
    """

    def __init__(
        self,
        max_requests: int = RATE_LIMIT_PER_MINUTE,
        window_seconds: int = WINDOW_SECONDS,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, tuple[float, int]] = {}

    def allow(
        self,
        client: str,
        max_requests: int | None = None,
        now: float | None = None,
    ) -> bool:
        """Records one request and reports whether it is within the limit.

        max_requests overrides the default, so an expensive endpoint can have a
        tighter limit. Pass a distinct client key per limit, so the counts stay
        separate.
        """
        limit = self.max_requests if max_requests is None else max_requests
        now = time.monotonic() if now is None else now
        window_start, count = self._hits.get(client, (now, 0))
        if now - window_start >= self.window_seconds:
            window_start, count = now, 0
        self._hits[client] = (window_start, count + 1)
        if len(self._hits) > MAX_TRACKED_CLIENTS:
            self._drop_expired(now)
        return count + 1 <= limit

    def _drop_expired(self, now: float) -> None:
        self._hits = {
            client: hit
            for client, hit in self._hits.items()
            if now - hit[0] < self.window_seconds
        }

    def reset(self) -> None:
        self._hits.clear()


limiter = FixedWindowLimiter()
