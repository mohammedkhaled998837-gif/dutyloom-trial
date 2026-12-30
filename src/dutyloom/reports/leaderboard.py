"""The traders ranked by whichever number the reader came for.

Most of the per-trader reports sort by one fixed thing: aging by what is oldest, punctuality by
the slowest payer, scorecard by what is owed. Each is right for its own question and none of
them lets a reader ask a different one without opening a different report - which is what a
broker does on the phone when somebody asks who the biggest clients are this quarter, or who
has stopped paying.

This is the same book ranked three ways from one read: by duty assessed, by what is still owed,
and by how many declarations were lodged. The ranking is a parameter rather than three commands,
because the rows are identical and only the order changes. Every figure is read through the rules
the other reports use, so a row here matches the statement behind it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import FIRST_INSTANT, format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter
from dutyloom.store.traders_repo import TraderFilter

BY_DUTY = "duty"
BY_OUTSTANDING = "outstanding"
BY_DECLARATIONS = "declarations"
RANKINGS = (BY_DUTY, BY_OUTSTANDING, BY_DECLARATIONS)

DEFAULT_LIMIT = 10


@dataclass(frozen=True)
class RankedTrader:
    """One trader's numbers, with the position they earned."""

    position: int
    trader: str
    name: str
    declarations: int
    duty: Money
    outstanding: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "position": self.position,
            "trader": self.trader,
            "name": self.name,
            "declarations": self.declarations,
            "duty": self.duty.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
        }


@dataclass(frozen=True)
class LeaderboardReport:
    """The ranked traders, with the total the ranking adds up to."""

    ranking: str
    since: datetime | None
    until: datetime | None
    rows: tuple[RankedTrader, ...]

    @property
    def duty(self) -> Money:
        return Money(sum(row.duty.cents for row in self.rows))

    @property
    def outstanding(self) -> Money:
        return Money(sum(row.outstanding.cents for row in self.rows))

    def to_dict(self) -> dict[str, Any]:
        return {
            "ranking": self.ranking,
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "traders": len(self.rows),
            "duty": self.duty.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def _figures(
    declarations: list[Declaration], figures: dict[str, tuple[Money, Money]]
) -> tuple[int, Money, Money]:
    """One trader's lodged count, duty assessed and what is still owed."""
    lodged = 0
    duty = Money.zero()
    outstanding = Money.zero()
    for declaration in declarations:
        if declaration.state in {
            DeclarationState.LODGED,
            DeclarationState.ASSESSED,
            DeclarationState.PAID,
            DeclarationState.RELEASED,
        }:
            lodged += 1
        if declaration.id in figures:
            total, due = figures[declaration.id]
            duty += total
            outstanding += due
    return lodged, duty, outstanding


def sort_key(ranking: str) -> Any:
    """The order a ranking asks for, with the trader code breaking every tie.

    A tie has to be broken the same way every time or two runs of the same report disagree about
    who is third, and a report that changes its own answer is not worth reading.
    """
    if ranking == BY_OUTSTANDING:
        return lambda row: (-row.outstanding.cents, row.trader)
    if ranking == BY_DECLARATIONS:
        return lambda row: (-row.declarations, -row.duty.cents, row.trader)
    return lambda row: (-row.duty.cents, row.trader)


def build(
    repos: Repos,
    *,
    ranking: str = BY_DUTY,
    limit: int = DEFAULT_LIMIT,
    since: datetime | None = None,
    until: datetime | None = None,
) -> LeaderboardReport:
    """Rank the traders by ``ranking`` and keep the top ``limit``.

    A trader with nothing lodged in the window is left out rather than ranked last: a leaderboard
    of a hundred traders where eighty have zero is a list nobody reads to the end. The window
    reads the day the declaration was created, so the ranking answers "this quarter" the same way
    the volume report does.
    """
    if ranking not in RANKINGS:
        raise ValueError(f"unknown ranking: {ranking}")
    start = since
    end = until
    stop = until or repos.session.tomorrow()
    balances = repos.assessments.balances_before(stop)
    figures = {
        a.declaration_id: (a.total, balances[a.id])
        for a in repos.assessments.finalised_in_window(start=FIRST_INSTANT, end=stop)
    }
    rows: list[RankedTrader] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        declarations = repos.declarations.all(DeclarationFilter(trader_id=trader.id, limit=None))
        if start is not None or end is not None:
            declarations = [
                declaration
                for declaration in declarations
                if (start is None or declaration.created_at >= start)
                and (end is None or declaration.created_at < end)
            ]
        if not declarations:
            continue
        lodged, duty, outstanding = _figures(
            [repos.declarations.before(d, end) for d in declarations], figures
        )
        rows.append(
            RankedTrader(
                position=0,
                trader=trader.code,
                name=trader.name,
                declarations=lodged,
                duty=duty,
                outstanding=outstanding,
            )
        )
    rows.sort(key=sort_key(ranking))
    keep = max(1, limit)
    ranked = tuple(
        RankedTrader(
            position=index + 1,
            trader=row.trader,
            name=row.name,
            declarations=row.declarations,
            duty=row.duty,
            outstanding=row.outstanding,
        )
        for index, row in enumerate(rows[:keep])
    )
    return LeaderboardReport(ranking=ranking, since=since, until=until, rows=ranked)


__all__ = [
    "BY_DECLARATIONS",
    "BY_DUTY",
    "BY_OUTSTANDING",
    "DEFAULT_LIMIT",
    "RANKINGS",
    "LeaderboardReport",
    "RankedTrader",
    "build",
    "sort_key",
]
