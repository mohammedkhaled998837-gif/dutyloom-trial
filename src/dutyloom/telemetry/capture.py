"""Crash capture: the ledger always, a collector only when one is configured."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dutyloom.metrics import METRICS
from dutyloom.telemetry import sentry
from dutyloom.telemetry.ledger import Crash, record


@dataclass(frozen=True)
class CaptureResult:
    """What the crash handler managed to do."""

    crash: Crash
    forwarded: bool


def capture(
    exc: BaseException,
    *,
    argv: tuple[str, ...] | list[str] = (),
    occurred_at: datetime | None = None,
    path: Path | None = None,
    transport: sentry.Transport | None = None,
) -> CaptureResult:
    """Record a crash locally, then forward it if a DSN is configured."""
    crash = record(exc, argv=argv, occurred_at=occurred_at, path=path)
    METRICS.record("crash.recorded", kind=crash.kind)
    forwarded = sentry.capture(crash, transport=transport)
    if forwarded:
        METRICS.record("crash.forwarded", kind=crash.kind)
    return CaptureResult(crash=crash, forwarded=forwarded)
