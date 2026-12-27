"""Blocks a client that keeps sending wrong keys (guessing)."""
import os
import time
from collections import defaultdict, deque

from fastapi import Request


class FailureLimiter:
    def __init__(self, max_failures: int = 5, window_seconds: int = 900, clock=time.monotonic):
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self.clock = clock
        self._failures: dict[str, deque] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque:
        failures = self._failures[key]
        while failures and now - failures[0] >= self.window_seconds:
            failures.popleft()
        if not failures:
            self._failures.pop(key, None)
        return failures

    def blocked_for(self, key: str) -> int:
        """Seconds the client must still wait, or 0 if it may try."""
        now = self.clock()
        failures = self._prune(key, now)
        if len(failures) < self.max_failures:
            return 0
        return int(self.window_seconds - (now - failures[0])) + 1

    def record_failure(self, key: str) -> None:
        self._failures[key].append(self.clock())

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self._failures.clear()
        else:
            self._failures.pop(key, None)


def client_ip(request: Request) -> str:
    # X-Forwarded-For can be forged by anyone, so it is trusted ONLY behind a proxy that sets it.
    if os.getenv("TRUST_PROXY_HEADERS") == "1":
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


_max = int(os.getenv("AUTH_MAX_FAILURES", "5"))
_window = int(os.getenv("AUTH_WINDOW_SECONDS", "900"))
admin_limiter = FailureLimiter(_max, _window)
agent_limiter = FailureLimiter(_max, _window)