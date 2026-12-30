"""One month of money, added up the way a broker closes the books.

A broker closes a month by answering four questions: what duty did we assess, what
did we collect, what came back, and what is still owed at the end of the month.
Each answer comes from a different table, so this report reads them together and
states the date range it used, because a month-end figure without its window is
not a figure anybody can check.

Reversed payments are counted separately and never as collection: the money
arrived and left again, and a month that counts it twice is a month that lies.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, format_instant
from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger import balance_for
from dutyloom.money import Money


@dataclass(frozen=True)
class MonthWindow:
    """The first and last instant of one calendar month, on the desk's calendar.

    The window used to be cut in UTC, so for a desk two hours ahead the first two hours of a month
    landed in the month before: a payment taken at 00:10 on the first was counted in the old month,
    and a close that said so was wrong by that payment. ``tz`` is the operator's calendar - the same
    one ``repos.today()`` already reads - and the boundaries are that calendar's midnights.
    """

    year: int
    month: int
    tz: tzinfo = UTC

    def __post_init__(self) -> None:
        if not 1 <= self.month <= 12:
            raise DutyloomError(
                ErrorCode.INVALID_PERIOD,
                "month must be between 1 and 12",
                details={"month": self.month},
            )
        if not 1900 <= self.year <= 9999:
            raise DutyloomError(
                ErrorCode.INVALID_PERIOD,
                "year is outside the range this ledger accepts",
                details={"year": self.year},
            )

    @classmethod
    def parse(cls, text: str, *, tz: tzinfo = UTC) -> MonthWindow:
        """Read ``YYYY-MM``, refusing anything that is not a real month."""
        parts = text.strip().split("-")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise DutyloomError(
                ErrorCode.INVALID_PERIOD,
                "month must be written as YYYY-MM",
                details={"value": text},
            )
        return cls(year=int(parts[0]), month=int(parts[1]), tz=tz)

    @property
    def starts_at(self) -> datetime:
        return datetime(self.year, self.month, 1, tzinfo=self.tz)

    @property
    def ends_at(self) -> datetime:
        if self.month == 12:
            return datetime(self.year + 1, 1, 1, tzinfo=self.tz)
        return datetime(self.year, self.month + 1, 1, tzinfo=self.tz)

    @property
    def label(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"

    def to_dict(self) -> dict[str, object]:
        return {
            "month": self.label,
            "starts_at": format_instant(self.starts_at),
            "ends_at": format_instant(self.ends_at),
            "calendar": str(self.tz),
        }


@dataclass(frozen=True)
class MoneyLine:
    """A count and a total, the shape every answer in this report takes."""

    count: int
    total: Money

    def to_dict(self) -> dict[str, object]:
        return {"count": self.count, "total": self.total.format(symbol="$")}


@dataclass(frozen=True)
class MonthClose:
    """The four answers, plus the window they were measured over."""

    window: MonthWindow
    assessed: MoneyLine
    collected: MoneyLine
    reversed: MoneyLine
    outstanding: MoneyLine
    refunded: MoneyLine = field(default_factory=lambda: MoneyLine(count=0, total=Money.zero()))
    written_off: MoneyLine = field(default_factory=lambda: MoneyLine(count=0, total=Money.zero()))
    recovered: MoneyLine = field(default_factory=lambda: MoneyLine(count=0, total=Money.zero()))

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "assessed": self.assessed.to_dict(),
                "collected": self.collected.to_dict(),
                "reversed": self.reversed.to_dict(),
                "outstanding": self.outstanding.to_dict(),
                "refunded": self.refunded.to_dict(),
                "written_off": self.written_off.to_dict(),
                "recovered": self.recovered.to_dict(),
            }
        )
        return payload


def _line(amounts: list[Money]) -> MoneyLine:
    total = Money.zero()
    for amount in amounts:
        total = total + amount
    return MoneyLine(count=len(amounts), total=total)


def build(repos: Repos, window: MonthWindow, *, trader_id: str | None = None) -> MonthClose:
    """Close one month for one trader, or for the whole ledger."""
    assessments = repos.assessments.finalised_in_window(
        start=window.starts_at, end=window.ends_at, trader_id=trader_id
    )
    payments = repos.billing.payments_in_window(
        start=window.starts_at, end=window.ends_at, trader_id=trader_id
    )
    collected = [p.amount for p in payments if not p.is_reversed]
    reversed_amounts = [p.amount for p in payments if p.is_reversed]
    outstanding: list[Money] = []
    for assessment in repos.assessments.outstanding(trader_id):
        if assessment.created_at < window.ends_at:
            balance = balance_for(repos, assessment).outstanding
            if balance.cents > 0:
                outstanding.append(balance)
    refunds = repos.refunds.paid_in_window(start=window.starts_at, end=window.ends_at)
    # Imported here, not at the top: the abandonment report reads MonthWindow from
    # this module, and one of the two has to import the other late.
    from dutyloom.reports import write_offs  # noqa: PLC0415

    abandoned = write_offs.build(repos, window, trader_id=trader_id)
    return MonthClose(
        window=window,
        assessed=_line([assessment.total for assessment in assessments]),
        collected=_line(collected),
        reversed=_line(reversed_amounts),
        outstanding=_line(outstanding),
        refunded=_line([claim.amount for claim in refunds]),
        # What the month gave up on, and what came back for older debts: a close that
        # leaves them out reads as a month where nothing was decided and nothing moved.
        written_off=MoneyLine(count=abandoned.written_count, total=abandoned.written_off),
        recovered=MoneyLine(count=abandoned.recovered_count, total=abandoned.recovered),
    )


def today_window(today: date) -> MonthWindow:
    """The month a date falls in, for a caller that has no month in mind."""
    return MonthWindow(year=today.year, month=today.month)


__all__ = ["MoneyLine", "MonthClose", "MonthWindow", "build", "today_window"]
