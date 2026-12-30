"""How much room each trader has left under the ceiling they trade on.

A ceiling is only useful if somebody reads it before the lodgement is refused. The
report answers that in one screen: what each trader owes, what their ceiling is, how
much of it is used and whether they are already past it. Traders without a ceiling
are listed apart, because "no ceiling" is a decision too and it should be visible
rather than absent from the list.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.traders import Trader
from dutyloom.store.traders_repo import TraderFilter

#: A trader this far into their ceiling is worth a word before the next lodgement.
NEARLY_FULL_PERCENT = Decimal("80")


@dataclass(frozen=True)
class CeilingLine:
    """One trader's position against their ceiling."""

    trader: Trader
    exposure: Money

    @property
    def limit(self) -> Money:
        return self.trader.credit_limit or Money.zero()

    @property
    def headroom(self) -> Money:
        return Money(max(0, self.limit.cents - self.exposure.cents))

    @property
    def percent_used(self) -> Decimal:
        """How much of the ceiling is used, to two places.

        A ceiling of zero cannot be measured against, and it cannot be set through the
        command, so it is reported as fully used rather than divided by.
        """
        if self.limit.cents <= 0:
            return Decimal("100.00")
        return (Decimal(self.exposure.cents) * 100 / Decimal(self.limit.cents)).quantize(Decimal("0.01"))

    @property
    def over_limit(self) -> bool:
        return self.exposure.cents > self.limit.cents

    @property
    def nearly_full(self) -> bool:
        return not self.over_limit and self.percent_used >= NEARLY_FULL_PERCENT

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader.code,
            "name": self.trader.name,
            "credit_limit": self.limit.format(symbol="$"),
            "exposure": self.exposure.format(symbol="$"),
            "headroom": self.headroom.format(symbol="$"),
            "percent_used": f"{self.percent_used:.2f}",
            "over_limit": self.over_limit,
            "nearly_full": self.nearly_full,
        }


@dataclass(frozen=True)
class CreditCeilingReport:
    """Traders trading against a ceiling, and traders trading without one."""

    rows: tuple[CeilingLine, ...]
    unlimited: tuple[str, ...] = ()

    @property
    def over_limit(self) -> int:
        return sum(1 for row in self.rows if row.over_limit)

    @property
    def nearly_full(self) -> int:
        return sum(1 for row in self.rows if row.nearly_full)

    def to_dict(self) -> dict[str, Any]:
        return {
            "traders": len(self.rows),
            "over_limit": self.over_limit,
            "nearly_full": self.nearly_full,
            "unlimited": len(self.unlimited),
            "rows": [row.to_dict() for row in self.rows],
            "without_ceiling": list(self.unlimited),
        }


def build(repos: Repos) -> CreditCeilingReport:
    """Read every trader's ceiling against what they owe, worst position first."""
    traders = repos.traders.all(TraderFilter(limit=None))
    rows: list[CeilingLine] = []
    unlimited: list[str] = []
    for trader in traders:
        if trader.credit_limit is None:
            unlimited.append(trader.code)
            continue
        rows.append(
            CeilingLine(
                trader=trader,
                exposure=repos.assessments.outstanding_total(trader.id),
            )
        )
    rows.sort(key=lambda line: (-line.percent_used, line.trader.code))
    return CreditCeilingReport(rows=tuple(rows), unlimited=tuple(sorted(unlimited)))


__all__ = ["CeilingLine", "CreditCeilingReport", "build"]
