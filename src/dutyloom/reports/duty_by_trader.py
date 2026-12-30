"""Charged, collected and outstanding, trader by trader, over one window.

Duty by heading answers where the money came from and duty by month answers when it came.
Neither answers the question a broker asks when a client calls: what have we charged you, what
have you paid, and what is left. The statement answers it for one trader and this answers it
for all of them at once, in the same shape, so the list can be sorted by what is owed.

Collection is gross receipts in the period. Outstanding uses the balance at close.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import trial_balance
from dutyloom.store.traders_repo import TraderFilter

BASIS_POINTS = 10_000


@dataclass(frozen=True)
class TraderDuty:
    """One trader's charging and collecting inside the window."""

    trader: str
    name: str
    declarations: int
    assessed: Money
    collected: Money
    outstanding: Money
    book: trial_balance.TrialBalance | None = None

    @property
    def collected_share_bp(self) -> int:
        """What part of this trader's charge came in inside the same window.

        Capped at full: a trader who paid an older debt in the same window can pay more than
        they were charged, and a share above a hundred percent would read as an error rather
        than as the good news it is.
        """
        if self.assessed.cents <= 0:
            return 0
        return min(BASIS_POINTS, self.collected.cents * BASIS_POINTS // self.assessed.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            **(self.book.figures() if self.book else {}),
            "trader": self.trader,
            "name": self.name,
            "declarations": self.declarations,
            "assessed": self.assessed.format(symbol="$"),
            "collected": self.collected.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "collected_share_bp": self.collected_share_bp,
        }


@dataclass(frozen=True)
class DutyByTraderReport:
    """Every trader charged in the window, the one owing most first."""

    since: datetime | None
    until: datetime | None
    rows: tuple[TraderDuty, ...]

    @property
    def assessed(self) -> Money:
        return Money(sum(row.assessed.cents for row in self.rows))

    @property
    def collected(self) -> Money:
        return Money(sum(row.collected.cents for row in self.rows))

    @property
    def outstanding(self) -> Money:
        return Money(sum(row.outstanding.cents for row in self.rows))

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "traders": len(self.rows),
            "assessed": self.assessed.format(symbol="$"),
            "collected": self.collected.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    # cap:ok the rows are cut for display; the duty and payments are read whole above
    limit: int = 100,
) -> DutyByTraderReport:
    """Duty per trader over the window, the largest outstanding balance first.

    A trader charged in the window appears even if they have paid in full, because the row
    that says "nothing left" is the answer somebody is looking for. A payment with no charge in
    the same window does not create a row: the report is about what was charged.
    """
    now = repos.session.clock.now()
    start = since or datetime(1970, 1, 1, tzinfo=now.tzinfo)
    end = until or repos.session.tomorrow()
    rows = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        book = trial_balance.build(repos, since=start, until=end, trader_id=trader.id)
        if not any(book.movement(key).count for key in ("charges", "amendments", "voids")):
            continue
        rows.append(
            TraderDuty(
                trader=trader.code,
                name=trader.name,
                declarations=book.movement("charges").count,
                assessed=book.movement("charges").total,
                collected=book.movement("receipts").total,
                outstanding=book.outstanding,
                book=book,
            )
        )
    rows.sort(key=lambda row: (-row.outstanding.cents, -row.assessed.cents, row.trader))
    return DutyByTraderReport(since=since, until=until, rows=tuple(rows[:limit]))


__all__ = ["DutyByTraderReport", "TraderDuty", "build"]
