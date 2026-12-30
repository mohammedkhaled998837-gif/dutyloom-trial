"""Time is injected, never read from the domain.

Domain rules that depend on "now" - hold expiry, late fees, aging buckets -
take a :class:`Clock`. Tests use :class:`FixedClock`, the CLI uses
:class:`SystemClock`, and nothing in between calls ``datetime.now``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Final, Protocol, runtime_checkable

from dutyloom.errors import DutyloomError, ErrorCode

UTC: Final = timezone.utc


@runtime_checkable
class Clock(Protocol):
    """A source of the current instant, always timezone aware."""

    def now(self) -> datetime:
        """Return the current instant in UTC."""
        ...


@dataclass(frozen=True)
class SystemClock:
    """Reads the wall clock; the only place the real time enters the program."""

    def now(self) -> datetime:
        return datetime.now(tz=UTC)


@dataclass
class FixedClock:
    """A clock that only moves when a test moves it."""

    instant: datetime
    _history: list[datetime] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.instant.tzinfo is None:
            raise ValueError("FixedClock needs an aware instant")
        self.instant = self.instant.astimezone(UTC)

    def now(self) -> datetime:
        self._history.append(self.instant)
        return self.instant

    def advance(self, delta: timedelta) -> None:
        self.instant = self.instant + delta

    def set(self, instant: datetime) -> None:
        if instant.tzinfo is None:
            raise ValueError("FixedClock needs an aware instant")
        self.instant = instant.astimezone(UTC)

    def calls(self) -> int:
        return len(self._history)


def utc_now() -> datetime:
    """Convenience for CLI wiring and migrations, never for domain rules."""
    return datetime.now(tz=UTC)


def day_of(instant: datetime, tz: tzinfo = UTC) -> date:
    """The calendar day an instant falls on, in the calendar the desk reads.

    A receipt taken at 23:30 in Cairo is 21:30 UTC, and it is a different day in each calendar.
    Reading ``.date()`` off a UTC timestamp answers the UTC day, so anything taken between the
    evening handover and midnight UTC lands on yesterday's report, and a payment made the same
    afternoon can read as late. Every age, delay, deadline and "today" goes through here.
    """
    if instant.tzinfo is None:
        raise ValueError("day_of needs an aware instant")
    return instant.astimezone(tz).date()


def elapsed_days(start: datetime, end: datetime, tz: tzinfo = UTC) -> int:
    """Whole days between two instants, on the desk's calendar, never negative.

    A wait measured in UTC days is a wait measured on the wrong calendar: a job taken in at
    22:00 in Cairo and finished at 08:00 the next morning is one day's work, not none. A clock
    that moved backwards between the two events would otherwise produce a negative age and
    quietly pull an average down.
    """
    return max(0, (day_of(end, tz) - day_of(start, tz)).days)


def day_window(day: date, tz: tzinfo = UTC) -> tuple[datetime, datetime]:
    """The instants that bound a calendar day: its first moment, and the next day's first.

    A reporting window is two instants, not two dates. Filtering a stored UTC instant with
    ``>= '2026-03-01'`` silently drops the hours the desk worked on the first of the month
    before the UTC day began.
    """
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
    return start.astimezone(UTC), end.astimezone(UTC)


def start_of_day(day: date) -> datetime:
    """Midnight UTC of the given date; hire windows are stored in UTC."""
    return datetime.combine(day, time.min, tzinfo=UTC)


def end_of_day(day: date) -> datetime:
    """The last instant of the given date in UTC terms."""
    return datetime.combine(day, time.max, tzinfo=UTC)


def parse_instant(text: str) -> datetime:
    """Parse an ISO-8601 instant, requiring an explicit offset."""
    raw = text.strip()
    if not raw:
        raise DutyloomError(ErrorCode.INVALID_DATE, "instant is empty")
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DutyloomError(
            ErrorCode.INVALID_DATE, "instant is not ISO-8601", details={"value": text}
        ) from exc
    if parsed.tzinfo is None:
        raise DutyloomError(
            ErrorCode.INVALID_DATE,
            "instant needs an explicit UTC offset",
            details={"value": text},
        )
    return parsed.astimezone(UTC)


def parse_day(text: str) -> date:
    """Parse ``YYYY-MM-DD`` into a date."""
    raw = text.strip()
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise DutyloomError(
            ErrorCode.INVALID_DATE, "date is not YYYY-MM-DD", details={"value": text}
        ) from exc


def format_instant(instant: datetime) -> str:
    """Render an instant the way the CLI prints it: UTC, seconds, ``Z``."""
    if instant.tzinfo is None:
        raise ValueError("format_instant needs an aware instant")
    return instant.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
