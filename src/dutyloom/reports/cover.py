"""How much of what is owed is not covered by any facility.

A bond is what makes deferred duty a promise rather than a hope: while a facility has headroom
the authority has something to call on. The capacity report asks whether a trader can lodge
today; this one asks the other question, the one a credit committee asks at month end: of the
money still owed, how much sits behind a facility at all.

The answer is not a sum of two columns. Headroom is not earmarked against a particular
assessment, so what is uncovered is the trader's outstanding duty less whatever their active
facilities could still answer for, floored at zero. A trader with no bond at all is uncovered
by everything they owe, which is the row the report exists to produce.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.spec.billing import Bond
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter
from dutyloom.store.traders_repo import TraderFilter


@dataclass(frozen=True)
class CoverLine:
    """One trader's debt and the facilities that stand behind it."""

    trader: str
    name: str
    outstanding: Money
    headroom: Money
    bonds: int
    lapsed_bonds: int

    @property
    def uncovered(self) -> Money:
        """What is owed beyond what the active facilities could still answer for.

        Floored at zero because headroom is not a debt: a trader with a large unused bond and
        a small balance is not owed anything by the ledger, whatever the subtraction says.
        """
        return Money(max(0, self.outstanding.cents - self.headroom.cents))

    @property
    def cover_ratio_bp(self) -> int:
        """Headroom as basis points of the outstanding duty, capped at full cover."""
        if self.outstanding.cents <= 0:
            return 0
        return min(10_000, self.headroom.cents * 10_000 // self.outstanding.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "name": self.name,
            "outstanding": self.outstanding.format(symbol="$"),
            "headroom": self.headroom.format(symbol="$"),
            "uncovered": self.uncovered.format(symbol="$"),
            "cover_ratio_bp": self.cover_ratio_bp,
            "bonds": self.bonds,
            "lapsed_bonds": self.lapsed_bonds,
        }


@dataclass(frozen=True)
class CoverReport:
    """Every trader with something outstanding, the least covered first."""

    rows: tuple[CoverLine, ...]
    as_of: datetime

    @property
    def uncovered(self) -> Money:
        return Money(sum(row.uncovered.cents for row in self.rows))

    @property
    def outstanding(self) -> Money:
        return Money(sum(row.outstanding.cents for row in self.rows))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "traders": len(self.rows),
            "outstanding": self.outstanding.format(symbol="$"),
            "uncovered": self.uncovered.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def headroom_of(bonds: list[Bond], now: datetime) -> tuple[Money, int, int]:
    """What the usable facilities could still answer for, and how many are not usable.

    ``bonds`` is every facility the trader holds. Only one that is active and not yet past its
    date counts towards headroom; the rest are counted so a trader whose bond lapsed last week
    reads differently from one who never had a bond.
    """
    headroom = Money.zero()
    usable = 0
    lapsed = 0
    for bond in bonds:
        if bond.is_usable_at(now):
            headroom = headroom + bond.available()
            usable += 1
        else:
            lapsed += 1
    return headroom, usable, lapsed


# cap:ok the rows are cut for display; every trader, declaration and bond is read and counted
def build(repos: Repos, *, trader_id: str | None = None, limit: int = 100) -> CoverReport:
    """One line per trader owing money, the least covered first.

    A trader with nothing outstanding is left out: cover is a question about debt, and a fully
    paid account answers it by not being asked.
    """
    now = repos.session.clock.now()
    traders = (
        [repos.traders.get(trader_id)]
        if trader_id is not None
        else repos.traders.all(TraderFilter(limit=None))
    )
    rows: list[CoverLine] = []
    for trader in traders:
        outstanding = Money.zero()
        for declaration in repos.declarations.all(DeclarationFilter(trader_id=trader.id, limit=None)):
            if declaration.state is DeclarationState.VOID:
                continue
            assessment = repos.assessments.current_for_declaration(declaration.id)
            if assessment is None:
                continue
            outstanding = outstanding + balance_for(repos, assessment).outstanding
        if outstanding.cents == 0:
            continue
        headroom, usable, lapsed = headroom_of(repos.billing.bonds(trader.id, limit=None), now)
        rows.append(
            CoverLine(
                trader=trader.code,
                name=trader.name,
                outstanding=outstanding,
                headroom=headroom,
                bonds=usable,
                lapsed_bonds=lapsed,
            )
        )
    rows.sort(key=lambda row: (-row.uncovered.cents, row.trader))
    return CoverReport(rows=tuple(rows[:limit]), as_of=now)


__all__ = ["CoverLine", "CoverReport", "build", "headroom_of"]
