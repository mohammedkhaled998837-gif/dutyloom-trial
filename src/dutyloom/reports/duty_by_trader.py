"""Charged, collected and outstanding, trader by trader, over one window.

Duty by heading answers where the money came from and duty by month answers when it came.
Neither answers the question a broker asks when a client calls: what have we charged you, what
have you paid, and what is left. The statement answers it for one trader and this answers it
for all of them at once, in the same shape, so the list can be sorted by what is owed.

Every figure is read through the same rules the statement uses - the assessment total, the
payments that stayed, and the balance rule - so a row here can never disagree with the
statement behind it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.ledger import balance_for
from dutyloom.money import Money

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
    end = until or now
    assessments = repos.assessments.finalised_in_window(start=start, end=end, limit=None)
    payments = repos.billing.payments_in_window(start=start, end=end, limit=None)

    charged: dict[str, list[int]] = {}
    outstanding: dict[str, int] = {}
    counts: dict[str, int] = {}
    for assessment in assessments:
        declaration = repos.declarations.get(assessment.declaration_id)
        trader_id = declaration.trader_id
        charged.setdefault(trader_id, []).append(assessment.total.cents)
        counts[trader_id] = counts.get(trader_id, 0) + 1
        due = balance_for(repos, assessment).outstanding
        outstanding[trader_id] = outstanding.get(trader_id, 0) + due.cents

    collected: dict[str, int] = {}
    for payment in payments:
        if payment.is_reversed:
            continue
        collected[payment.trader_id] = collected.get(payment.trader_id, 0) + payment.amount.cents

    rows = [
        TraderDuty(
            trader=repos.traders.get(trader_id).code,
            name=repos.traders.get(trader_id).name,
            declarations=counts[trader_id],
            assessed=Money(sum(cents)),
            collected=Money(collected.get(trader_id, 0)),
            outstanding=Money(outstanding.get(trader_id, 0)),
        )
        for trader_id, cents in charged.items()
    ]
    rows.sort(key=lambda row: (-row.outstanding.cents, -row.assessed.cents, row.trader))
    return DutyByTraderReport(since=since, until=until, rows=tuple(rows[:limit]))


__all__ = ["DutyByTraderReport", "TraderDuty", "build"]
