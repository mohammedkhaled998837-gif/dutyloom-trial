"""Inclusive date periods for quotas and claim windows.

A tariff quota covers a period such as a quarter, and a drawback claim is only
admissible inside a window measured from the date duty was paid. Both are
inclusive on their last day - the wording every tariff schedule uses - so the
period type here is closed at both ends and says so explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo

from dutyloom.clock import UTC, format_instant, parse_day
from dutyloom.errors import DutyloomError, ErrorCode


@dataclass(frozen=True, order=True)
class DatePeriod:
    """A period of calendar days, first and last day included."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise DutyloomError(
                ErrorCode.INVALID_PERIOD,
                "period ends before it starts",
                details={"start": self.start.isoformat(), "end": self.end.isoformat()},
            )

    @classmethod
    def parse(cls, start: str, end: str) -> DatePeriod:
        return cls(parse_day(start), parse_day(end))

    @classmethod
    def of(cls, start: date, end: date) -> DatePeriod:
        return cls(start, end)

    @classmethod
    def lasting(cls, start: date, days: int) -> DatePeriod:
        if days < 1:
            raise DutyloomError(
                ErrorCode.INVALID_PERIOD,
                "a period must last at least one day",
                details={"days": days},
            )
        return cls(start, start + timedelta(days=days - 1))

    def contains(self, day: date) -> bool:
        return self.start <= day <= self.end

    def overlaps(self, other: DatePeriod) -> bool:
        return self.start <= other.end and other.start <= self.end

    def days(self) -> int:
        return (self.end - self.start).days + 1

    def is_before(self, day: date) -> bool:
        return self.end < day

    def is_after(self, day: date) -> bool:
        return self.start > day

    def intersection(self, other: DatePeriod) -> DatePeriod | None:
        start = max(self.start, other.start)
        end = min(self.end, other.end)
        if end < start:
            return None
        return DatePeriod(start, end)

    def to_dict(self) -> dict[str, str]:
        return {"start": self.start.isoformat(), "end": self.end.isoformat()}


def period_covering(day: date, *, months: int = 3) -> DatePeriod:
    """The quarter-like period that contains a day, starting on the first of the month."""
    month_index = (day.month - 1) // months * months
    start = day.replace(month=month_index + 1, day=1)
    end_month = month_index + months
    year = start.year + (end_month // 12)
    month = end_month % 12 + 1
    next_start = date(year, 1, 1) if month == 1 else date(year, month, 1)
    return DatePeriod(start, next_start - timedelta(days=1))


def require_trend_months(months: int) -> int:
    """Refuse a trend that asks for no months at all.

    The duty trend and the bad-debt trend are the same walk over the same months, and each
    refused a window of nothing in its own words.
    """
    if months < 1:
        raise ValueError("a trend needs at least one month")
    return months


@dataclass(frozen=True)
class DayWindow:
    """The first and last instant of one calendar day, on the desk's calendar.

    A month is not the only window a desk closes: the cash-up at the end of the day asks the same
    question over one day, and it has the same trap. The window used to be cut in UTC everywhere, so
    a receipt taken at 00:10 in Cairo fell into yesterday. This is the day-shaped twin of
    ``MonthWindow``, and both take the operator's timezone.
    """

    day: date
    tz: tzinfo = UTC

    @classmethod
    def parse(cls, text: str, *, tz: tzinfo = UTC) -> DayWindow:
        """Read ``YYYY-MM-DD``, refusing anything that is not a real day."""
        try:
            return cls(day=parse_day(text), tz=tz)
        except DutyloomError as exc:
            raise DutyloomError(
                ErrorCode.INVALID_PERIOD,
                "day must be written as YYYY-MM-DD",
                details={"value": text},
            ) from exc

    @classmethod
    def today(cls, today: date, *, tz: tzinfo = UTC) -> DayWindow:
        """The window for the desk's today."""
        return cls(day=today, tz=tz)

    @property
    def starts_at(self) -> datetime:
        return datetime.combine(self.day, time.min, tzinfo=self.tz)

    @property
    def ends_at(self) -> datetime:
        return datetime.combine(self.day + timedelta(days=1), time.min, tzinfo=self.tz)

    @property
    def label(self) -> str:
        return self.day.isoformat()

    def previous(self, days: int) -> DayWindow:
        """The window ``days`` before this one, keeping the calendar it was cut on."""
        if days < 0:
            raise DutyloomError(
                ErrorCode.INVALID_PERIOD,
                "a day cannot be a negative distance back",
                details={"days": days},
            )
        return DayWindow(day=self.day - timedelta(days=days), tz=self.tz)

    def to_dict(self) -> dict[str, object]:
        return {
            "day": self.label,
            "starts_at": format_instant(self.starts_at),
            "ends_at": format_instant(self.ends_at),
            "calendar": str(self.tz),
        }
