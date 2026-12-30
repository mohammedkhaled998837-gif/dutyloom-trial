"""Bounded retries with exponential backoff.

Two processes may open the same database at once, and SQLite answers a writer
that loses the race with ``database is locked``. That is a transient condition:
the right answer is to wait a moment and try again, not to fail the command and
not to spin forever. The policy here is the only place in the package that
decides how long to wait, and both the sleep and the randomness are injected so
a test can run the whole schedule without waiting for it.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from dutyloom.errors import DutyloomError, ErrorCode

T = TypeVar("T")

MAX_ATTEMPTS: int = 8
BASE_DELAY_SECONDS: float = 0.05
MAX_DELAY_SECONDS: float = 2.0
JITTER_RATIO: float = 0.25


@dataclass(frozen=True)
class RetryPolicy:
    """How many times to try, and how long to wait between tries."""

    attempts: int = MAX_ATTEMPTS
    base_delay: float = BASE_DELAY_SECONDS
    max_delay: float = MAX_DELAY_SECONDS
    jitter_ratio: float = JITTER_RATIO

    def __post_init__(self) -> None:
        if self.attempts < 1:
            raise DutyloomError(
                ErrorCode.CONFIG_INVALID,
                "a retry policy needs at least one attempt",
                details={"attempts": self.attempts},
            )
        if self.base_delay < 0 or self.max_delay < 0:
            raise DutyloomError(
                ErrorCode.CONFIG_INVALID,
                "retry delays cannot be negative",
                details={"base_delay": self.base_delay, "max_delay": self.max_delay},
            )
        if not 0.0 <= self.jitter_ratio < 1.0:
            raise DutyloomError(
                ErrorCode.CONFIG_INVALID,
                "jitter must be a fraction below one",
                details={"jitter_ratio": self.jitter_ratio},
            )

    def delay_for(self, attempt: int, *, random_value: float = 0.5) -> float:
        """The wait before ``attempt`` (1-based), with symmetric jitter."""
        if attempt < 1:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "attempt numbers start at one",
                details={"attempt": attempt},
            )
        multiplier: int = 2 ** (attempt - 1)
        raw = min(self.base_delay * multiplier, self.max_delay)
        if self.jitter_ratio == 0.0:
            return raw
        offset = (random_value - 0.5) * 2 * self.jitter_ratio
        return max(0.0, raw * (1.0 + offset))

    def to_dict(self) -> dict[str, object]:
        return {
            "attempts": self.attempts,
            "base_delay": round(self.base_delay, 6),
            "max_delay": round(self.max_delay, 6),
            "jitter_ratio": self.jitter_ratio,
        }


DEFAULT_POLICY = RetryPolicy()


def retry_call(
    operation: Callable[[], T],
    *,
    policy: RetryPolicy = DEFAULT_POLICY,
    retry_on: tuple[type[BaseException], ...] = (),
    should_retry: Callable[[BaseException], bool] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    random_value: Callable[[], float] = random.random,
    describe: str = "operation",
) -> T:
    """Run ``operation``, retrying a transient failure under ``policy``.

    A failure that is not retryable is re-raised untouched: the caller keeps the
    original exception, which is what makes a bug in the operation visible. When
    every attempt is spent the last failure is wrapped in a
    :class:`~dutyloom.errors.DutyloomError` so the CLI can report it in the usual
    envelope.
    """
    last: BaseException | None = None
    for attempt in range(1, policy.attempts + 1):
        try:
            return operation()
        except retry_on as exc:
            last = exc
            if should_retry is not None and not should_retry(exc):
                raise
            if attempt == policy.attempts:
                break
            sleep(policy.delay_for(attempt, random_value=random_value()))
    raise DutyloomError(
        ErrorCode.DATABASE_BUSY,
        f"{describe} did not succeed after {policy.attempts} attempts",
        details={
            "operation": describe,
            "attempts": policy.attempts,
            "last_error": str(last) if last is not None else "",
        },
    ) from last


def is_busy(error: BaseException) -> bool:
    """True for the SQLite failure that a later attempt can clear."""
    text = str(error).lower()
    return "locked" in text or "busy" in text


__all__ = [
    "DEFAULT_POLICY",
    "MAX_ATTEMPTS",
    "RetryPolicy",
    "is_busy",
    "retry_call",
]
