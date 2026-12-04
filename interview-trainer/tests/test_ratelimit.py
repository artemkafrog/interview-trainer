from app.core.ratelimit import FailedAttemptLimiter


class Clock:
    """Controllable time source."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make(clock: Clock) -> FailedAttemptLimiter:
    return FailedAttemptLimiter(max_failures=3, window_seconds=60, clock=clock)


def test_allows_until_limit_then_blocks():
    clock = Clock()
    limiter = make(clock)
    for _ in range(3):
        assert limiter.retry_after("ip") == 0
        limiter.register_failure("ip")
    assert 0 < limiter.retry_after("ip") <= 61


def test_keys_are_independent():
    limiter = make(Clock())
    for _ in range(3):
        limiter.register_failure("a")
    assert limiter.retry_after("a") > 0
    assert limiter.retry_after("b") == 0


def test_failures_expire_after_window():
    clock = Clock()
    limiter = make(clock)
    for _ in range(3):
        limiter.register_failure("ip")
    clock.now += 61
    assert limiter.retry_after("ip") == 0


def test_clear_resets_everything():
    limiter = make(Clock())
    for _ in range(3):
        limiter.register_failure("ip")
    limiter.clear()
    assert limiter.retry_after("ip") == 0
