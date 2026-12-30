"""How long each trader takes to pay a charge once it is raised.

Interest is the ledger's answer to a late payment, and ``report interest`` shows what the
lateness cost. It does not show who is late: a trader paying a week after every assessment
and a trader paying a month after one big one can carry the same interest, and they are not
the same customer to have on the book.

This report measures the gap itself, per trader, from the day the charge was raised to the
day it was covered in full. The mean says how the trader usually behaves and the worst case
says what a month looks like when it goes wrong; a trader with no settled charge is listed
as unpaid rather than dropped, because "raised and still open" is the answer someone is
actually looking for.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, elapsed_days, format_instant, parse_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.common import Row, int_of, optional_text_of, text_of


@dataclass(frozen=True)
class TraderPunctuality:
    """One trader's record of paying, measured in days."""

    trader: str
    raised: int
    settled: int
    days_total: int
    worst_days: int
    open_amount: Money

    @property
    def mean_days(self) -> int:
        """How long this trader usually takes, over the charges they actually settled."""
        if not self.settled:
            return 0
        return self.days_total // self.settled

    @property
    def still_open(self) -> int:
        return self.raised - self.settled

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "raised": self.raised,
            "settled": self.settled,
            "still_open": self.still_open,
            "mean_days": self.mean_days,
            "worst_days": self.worst_days,
            "open_amount": self.open_amount.format(symbol="$"),
        }


@dataclass(frozen=True)
class PunctualityReport:
    """Every trader with a charge raised in the window, slowest first."""

    since: datetime | None
    until: datetime | None
    rows: tuple[TraderPunctuality, ...]

    @property
    def mean_days(self) -> int:
        settled = sum(row.settled for row in self.rows)
        if not settled:
            return 0
        return sum(row.days_total for row in self.rows) // settled

    @property
    def open_amount(self) -> Money:
        return Money(sum(row.open_amount.cents for row in self.rows))

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "traders": len(self.rows),
            "mean_days": self.mean_days,
            "open_amount": self.open_amount.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def days_to_cover(raised_at: str, covered_at: str | None, tz: tzinfo = UTC) -> int | None:
    """Whole days between the charge and the payment that covered it.

    ``None`` means the charge is still open. A negative gap - a payment recorded before
    the charge it covers, which a clock correction can produce - is clamped to zero rather
    than counted as a trader paying early, since it is a data artefact and not behaviour.
    """
    if covered_at is None:
        return None
    return elapsed_days(parse_instant(raised_at), parse_instant(covered_at), tz)


def fold(rows: list[Row], trader_codes: dict[str, str], tz: tzinfo = UTC) -> tuple[TraderPunctuality, ...]:
    """Fold the settlement rows into one line per trader."""
    raised: dict[str, int] = {}
    settled: dict[str, int] = {}
    days: dict[str, int] = {}
    worst: dict[str, int] = {}
    open_cents: dict[str, int] = {}
    for row in rows:
        trader_id = text_of(row, "trader_id")
        raised[trader_id] = raised.get(trader_id, 0) + 1
        gap = days_to_cover(text_of(row, "raised_at"), optional_text_of(row, "covered_at"), tz)
        if gap is None:
            outstanding = int_of(row, "total_cents") - int_of(row, "allocated_cents")
            open_cents[trader_id] = open_cents.get(trader_id, 0) + max(0, outstanding)
            continue
        settled[trader_id] = settled.get(trader_id, 0) + 1
        days[trader_id] = days.get(trader_id, 0) + gap
        worst[trader_id] = max(worst.get(trader_id, 0), gap)

    lines = [
        TraderPunctuality(
            trader=trader_codes.get(trader_id, trader_id),
            raised=raised[trader_id],
            settled=settled.get(trader_id, 0),
            days_total=days.get(trader_id, 0),
            worst_days=worst.get(trader_id, 0),
            open_amount=Money(open_cents.get(trader_id, 0)),
        )
        for trader_id in raised
    ]
    return tuple(sorted(lines, key=lambda line: (-line.mean_days, -line.open_amount.cents, line.trader)))


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
) -> PunctualityReport:
    """Payment behaviour per trader, for the charges raised in the window."""
    rows = repos.assessments.settlement_rows(since=since, until=until)
    codes = {
        trader_id: repos.traders.get(trader_id).code
        for trader_id in {text_of(row, "trader_id") for row in rows}
    }
    return PunctualityReport(since=since, until=until, rows=fold(rows, codes, repos.session.timezone))


__all__ = ["PunctualityReport", "TraderPunctuality", "build", "days_to_cover", "fold"]
