"""In-memory limiter for failed login attempts.

The state lives inside one process. With several uvicorn workers the
effective limit is ``workers * max_failures``; move the counters to Redis
if exact limits are ever needed.
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

_SWEEP_THRESHOLD = 10_000


class FailedAttemptLimiter:
    """Sliding-window counter of failures per key (e.g. client IP)."""

    def __init__(
        self,
        max_failures: int = 5,
        window_seconds: int = 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Configure the limit, the window length and the time source."""
        self._max = max_failures
        self._window = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        """Drop expired failures of ``key`` and return what is left."""
        attempts = self._failures[key]
        while attempts and now - attempts[0] >= self._window:
            attempts.popleft()
        return attempts

    def _sweep(self, now: float) -> None:
        """Forget keys without recent failures to bound memory use."""
        for key in list(self._failures):
            if not self._prune(key, now):
                del self._failures[key]

    def retry_after(self, key: str) -> int:
        """Return seconds to wait before ``key`` may try again, or 0."""
        with self._lock:
            now = self._clock()
            attempts = self._prune(key, now)
            if len(attempts) < self._max:
                return 0
            return max(1, int(self._window - (now - attempts[0])) + 1)

    def register_failure(self, key: str) -> None:
        """Record one failed attempt for ``key``."""
        with self._lock:
            now = self._clock()
            if len(self._failures) > _SWEEP_THRESHOLD:
                self._sweep(now)
            self._prune(key, now).append(now)

    def clear(self) -> None:
        """Forget all recorded failures (used by tests)."""
        with self._lock:
            self._failures.clear()


# Shared limiter for the login endpoint: 5 failures per minute per IP.
login_limiter = FailedAttemptLimiter(max_failures=5, window_seconds=60)
