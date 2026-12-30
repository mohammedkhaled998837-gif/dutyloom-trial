"""What the ledger gave up on, month by month.

One month's write-off figure says nothing on its own: a month with a single large
abandonment and a month where a dozen small ones were recovered look identical in a
total. This report puts the months side by side, so a trend is visible - the point of a
trend being that a broker can see whether the money it stops expecting is growing.

Recoveries are dated from the audit trail, because a recovery is a movement recorded on
the write-off it came against and has no table of its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.periods import require_trend_months
from dutyloom.reports.month_close import MonthWindow
from dutyloom.store.audit_repo import AuditFilter


@dataclass(frozen=True)
class BadDebtMonth:
    """One month of abandonment, recovery and money given back."""

    window: MonthWindow
    written_off: Money
    written_count: int
    recovered: Money
    recovered_count: int
    credit_refunded: Money

    @property
    def net(self) -> Money:
        """What the month cost after what came back, for a trend a person can read."""
        return Money(self.written_off.cents - self.recovered.cents)

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "written_off": self.written_off.format(symbol="$"),
                "written_count": self.written_count,
                "recovered": self.recovered.format(symbol="$"),
                "recovered_count": self.recovered_count,
                "credit_refunded": self.credit_refunded.format(symbol="$"),
                "net": self.net.format(symbol="$"),
            }
        )
        return payload


@dataclass(frozen=True)
class BadDebtTrend:
    """The months, oldest first, with the totals behind them."""

    months: tuple[BadDebtMonth, ...]

    @property
    def total_written_off(self) -> Money:
        return Money(sum(month.written_off.cents for month in self.months))

    @property
    def total_recovered(self) -> Money:
        return Money(sum(month.recovered.cents for month in self.months))

    def to_dict(self) -> dict[str, Any]:
        return {
            "months": len(self.months),
            "total_written_off": self.total_written_off.format(symbol="$"),
            "total_recovered": self.total_recovered.format(symbol="$"),
            "total_net": Money(self.total_written_off.cents - self.total_recovered.cents).format(symbol="$"),
        }


def _recoveries(repos: Repos, window: MonthWindow) -> list[tuple[str, Money]]:
    events = repos.audit.all(AuditFilter(entity="write_off", since=window.starts_at, limit=None))
    found: list[tuple[str, Money]] = []
    for event in events:
        if event.action != "recover" or event.at > window.ends_at:
            continue
        amount = event.payload.get("amount_cents")
        if isinstance(amount, int):
            found.append((event.entity_id, Money(amount)))
    return found


def _month(repos: Repos, window: MonthWindow) -> BadDebtMonth:
    written = repos.write_offs.in_window(start=window.starts_at, end=window.ends_at)
    recovered = _recoveries(repos, window)
    given_back = repos.credit_refunds.in_window(start=window.starts_at, end=window.ends_at)
    return BadDebtMonth(
        window=window,
        written_off=Money(sum(row.amount.cents for row in written)),
        written_count=len(written),
        recovered=Money(sum(amount.cents for _, amount in recovered)),
        recovered_count=len(recovered),
        credit_refunded=Money(sum(refund.amount.cents for refund in given_back)),
    )


def _shift(window: MonthWindow, back: int) -> MonthWindow:
    """The month ``back`` months before this one, without touching its day."""
    index = (window.year * 12 + (window.month - 1)) - back
    return MonthWindow(year=index // 12, month=index % 12 + 1)


def build(repos: Repos, window: MonthWindow, *, months: int = 6) -> BadDebtTrend:
    """The last ``months`` months ending with ``window``, oldest first."""
    require_trend_months(months)
    windows = [_shift(window, back) for back in range(months - 1, -1, -1)]
    return BadDebtTrend(months=tuple(_month(repos, item) for item in windows))


def current_window(today: date) -> MonthWindow:
    return MonthWindow(year=today.year, month=today.month)


__all__ = ["BadDebtMonth", "BadDebtTrend", "build", "current_window"]
