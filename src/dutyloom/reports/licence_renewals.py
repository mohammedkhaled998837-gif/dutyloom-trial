"""The evidence behind a licence renewal, one licence at a time.

A renewal application is not a form: the authority asks what the licence was used for, and the
desk has to answer with the declarations that cleared under it, the goods they carried and the
duty that came with them. Building that answer by hand for each licence in the batch is the
work this report does once.

The licences come from the expiring list, soonest first, including the ones that have already
lapsed - a lapsed licence is the most urgent, not the least. The use behind each one is read
from the assessed lines that name its reference, which is the snapshot of what it was lodged
under and not what the declaration says today.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.validation import require_horizon
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.spec.common import int_of


@dataclass(frozen=True)
class RenewalCase:
    """One licence, what it carried, and how long is left to renew it."""

    licence: str
    licence_id: str
    trader: str
    heading: str
    authority: str
    valid_to: str
    days_left: int
    declarations: int
    lines: int
    quantity: Quantity
    duty: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "licence": self.licence,
            "licence_id": self.licence_id,
            "trader": self.trader,
            "heading": self.heading,
            "authority": self.authority,
            "valid_to": self.valid_to,
            "days_left": self.days_left,
            "declarations": self.declarations,
            "lines": self.lines,
            "quantity": self.quantity.format(),
            "duty": self.duty.format(symbol="$"),
        }


@dataclass(frozen=True)
class RenewalReport:
    """The renewal cases inside the window, the ones with the most duty behind them first."""

    within_days: int
    as_of: date
    rows: tuple[RenewalCase, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "within_days": self.within_days,
            "as_of": self.as_of.isoformat(),
            "cases": len(self.rows),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, within_days: int = 60, limit: int | None = None) -> RenewalReport:
    """Read every licence inside the window and what was lodged under it."""
    require_horizon(within_days, field="within_days")
    today = repos.today()
    horizon = today.toordinal() + within_days
    rows: list[RenewalCase] = []
    for licence in repos.licences.expiring(on_or_before=date.fromordinal(horizon)):
        trader = repos.traders.get(licence.trader_id)
        heading = repos.tariff.get(licence.heading_id)
        used = repos.assessments.lines_for_licence(licence.reference, limit=limit)
        quantity = Quantity.zero()
        duty = Money.zero()
        for line in used:
            quantity = quantity + Quantity(int_of(line, "quantity_milli"))
            duty = duty + Money(int_of(line, "duty_cents"))
        rows.append(
            RenewalCase(
                licence=licence.reference,
                licence_id=licence.id,
                trader=trader.code,
                heading=heading.code,
                authority=licence.authority,
                valid_to=licence.period.end.isoformat(),
                days_left=licence.days_left(today),
                declarations=len({str(line["declaration"]) for line in used}),
                lines=len(used),
                quantity=quantity,
                duty=duty,
            )
        )
    rows.sort(key=lambda row: (-row.duty.cents, row.days_left, row.licence))
    return RenewalReport(within_days=within_days, as_of=today, rows=tuple(rows))
