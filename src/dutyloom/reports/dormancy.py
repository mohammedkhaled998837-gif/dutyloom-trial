"""Accounts that have stopped lodging, and what they still hold here.

A dormant trader is not a problem in itself - clients come and go - but a dormant account with a
bond, a credit balance or a licence the desk is still carrying is a problem nobody is looking at.
The bond keeps its room reserved, the credit sits unclaimed, and the licence renewal comes round
for an account that no longer trades.

Dormancy is measured from the last lodgement, which is the act that makes an account live. A trader
who has never lodged is listed apart from one who stopped: a new account has not gone quiet, it has
not started, and calling the two the same thing sends the wrong letter.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import elapsed_days, format_instant, parse_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.store.traders_repo import TraderFilter

DORMANT_DAYS = 90


@dataclass(frozen=True)
class DormantRow:
    """One trader who has not lodged inside the window, and what they still hold."""

    trader: str
    name: str
    status: str
    last_lodged: datetime | None
    days_quiet: int | None
    credit: Money
    bond_headroom: Money
    licences: int

    @property
    def never_lodged(self) -> bool:
        return self.last_lodged is None

    @property
    def holds_something(self) -> bool:
        return self.credit.cents > 0 or self.bond_headroom.cents > 0 or self.licences > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "name": self.name,
            "status": self.status,
            "last_lodged": format_instant(self.last_lodged) if self.last_lodged else None,
            "days_quiet": self.days_quiet,
            "never_lodged": self.never_lodged,
            "credit": self.credit.format(symbol="$"),
            "bond_headroom": self.bond_headroom.format(symbol="$"),
            "licences": self.licences,
            "holds_something": self.holds_something,
        }


@dataclass(frozen=True)
class DormancyReport:
    """The quiet accounts, the ones still holding something first."""

    as_of: datetime
    days: int
    rows: tuple[DormantRow, ...]

    @property
    def holding(self) -> tuple[DormantRow, ...]:
        return tuple(row for row in self.rows if row.holds_something)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": format_instant(self.as_of),
            "days": self.days,
            "traders": len(self.rows),
            "holding": len(self.holding),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, days: int = DORMANT_DAYS, limit: int | None = None) -> DormancyReport:
    """Every trader whose last lodgement is older than the window, or who never lodged."""
    now = repos.session.clock.now()
    last = repos.declarations.last_lodged()
    rows: list[DormantRow] = []
    for trader in repos.traders.all(TraderFilter(limit=limit)):
        stamp = last.get(trader.id)
        moment = parse_instant(stamp) if stamp else None
        quiet = elapsed_days(moment, now, repos.session.timezone) if moment is not None else None
        if quiet is not None and quiet <= days:
            continue
        bonds = repos.billing.bonds(trader.id, limit=None)
        headroom = Money(
            sum(max(0, bond.limit.cents - bond.used.cents) for bond in bonds if bond.is_usable_at(now))
        )
        rows.append(
            DormantRow(
                trader=trader.code,
                name=trader.name,
                status=trader.status.value,
                last_lodged=moment,
                days_quiet=quiet,
                credit=repos.billing.credit_balance(trader.id),
                bond_headroom=headroom,
                licences=len(repos.licences.all(trader.id, limit=None)),
            )
        )
    rows.sort(key=lambda row: (not row.holds_something, row.days_quiet or -1, row.trader))
    return DormancyReport(as_of=now, days=days, rows=tuple(rows))


__all__ = ["DORMANT_DAYS", "DormancyReport", "DormantRow", "build"]
