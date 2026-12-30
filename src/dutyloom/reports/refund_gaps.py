"""Money a trader has on account that nobody has claimed back.

A downward amendment leaves a payment bigger than the charge, and the difference sits on the
account: the trader paid it, nothing owes it, and until a refund claim is opened it is money the
broker is holding without a reason. Nothing reports that, because every report that mentions credit
looks at what was claimed rather than at what was left.

The gap is the trader's credit balance less the refund claims already standing against it. Claims
that were withdrawn or refused give the money back to the gap, because the balance was never paid
out - a refused claim is a claim the desk decided not to honour, not money that moved.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.domain.refunds import claimable
from dutyloom.money import Money
from dutyloom.spec.enums import RefundState
from dutyloom.store.traders_repo import TraderFilter

STANDING = frozenset({RefundState.OPEN, RefundState.SUBMITTED, RefundState.APPROVED})


@dataclass(frozen=True)
class RefundGapRow:
    """One trader's credit, what is claimed against it and what nobody has claimed."""

    trader: str
    name: str
    credit: Money
    claimed: Money
    claims: int

    @property
    def gap(self) -> Money:
        return claimable(self.credit, self.claimed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "name": self.name,
            "credit": self.credit.format(symbol="$"),
            "claimed": self.claimed.format(symbol="$"),
            "claims": self.claims,
            "gap": self.gap.format(symbol="$"),
        }


@dataclass(frozen=True)
class RefundGapReport:
    """The traders holding unclaimed credit, largest gap first."""

    as_of: datetime
    rows: tuple[RefundGapRow, ...]

    @property
    def gap_total(self) -> Money:
        return Money(sum(row.gap.cents for row in self.rows))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": format_instant(self.as_of),
            "traders": len(self.rows),
            "gap_total": self.gap_total.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, limit: int | None = None, only_with_gap: bool = True) -> RefundGapReport:
    """Every trader's credit against the claims standing on it."""
    rows: list[RefundGapRow] = []
    for trader in repos.traders.all(TraderFilter(limit=limit)):
        credit = repos.billing.credit_balance(trader.id)
        standing = [claim for claim in repos.refunds.for_trader(trader.id) if claim.state in STANDING]
        row = RefundGapRow(
            trader=trader.code,
            name=trader.name,
            credit=credit,
            claimed=Money(sum(claim.amount.cents for claim in standing)),
            claims=len(standing),
        )
        if only_with_gap and row.gap.cents == 0:
            continue
        rows.append(row)
    rows.sort(key=lambda row: (-row.gap.cents, row.trader))
    return RefundGapReport(as_of=repos.session.clock.now(), rows=tuple(rows))


__all__ = ["RefundGapReport", "RefundGapRow", "build"]
