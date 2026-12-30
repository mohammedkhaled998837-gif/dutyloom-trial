"""Duty deferred against a bond and not yet released, by how long it has been held.

A bond turns duty into a promise: the goods clear now and the money is owed on a date the facility
defines. The room is only free again when the deferral is released, so a draw nobody released is a
line on the bond that never comes back - and the trader whose duty it was may not even know the
bond is still carrying it.

Ageing is read from when the draw was recorded, in whole days, in the buckets a credit desk uses.
Nothing here decides a rule: the bucket boundaries are presentation, and the money is whatever the
ledger holds.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import day_of, format_instant, parse_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.common import int_of, text_of

BUCKETS: tuple[tuple[str, int], ...] = (("0-30", 30), ("31-60", 60), ("61-90", 90), ("90+", 10**6))


@dataclass(frozen=True)
class DeferralRow:
    """One draw still held on a bond."""

    bond: str
    declaration: str
    trader: str
    amount: Money
    days_held: int
    recorded_at: datetime

    @property
    def bucket(self) -> str:
        for label, ceiling in BUCKETS:
            if self.days_held <= ceiling:
                return label
        return BUCKETS[-1][0]

    def to_dict(self) -> dict[str, Any]:
        return {
            "bond": self.bond,
            "declaration": self.declaration,
            "trader": self.trader,
            "amount": self.amount.format(symbol="$"),
            "days_held": self.days_held,
            "bucket": self.bucket,
            "recorded_at": format_instant(self.recorded_at),
        }


@dataclass(frozen=True)
class BucketTotal:
    """One ageing bucket and what is sitting in it."""

    bucket: str
    draws: int
    amount: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "bucket": self.bucket,
            "draws": self.draws,
            "amount": self.amount.format(symbol="$"),
        }


@dataclass(frozen=True)
class DeferralAgingReport:
    """The draws still held, oldest first, and the buckets they fall in."""

    as_of: datetime
    rows: tuple[DeferralRow, ...]
    buckets: tuple[BucketTotal, ...]

    @property
    def held_total(self) -> Money:
        return Money(sum(row.amount.cents for row in self.rows))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": format_instant(self.as_of),
            "draws": len(self.rows),
            "held": self.held_total.format(symbol="$"),
            "buckets": [bucket.to_dict() for bucket in self.buckets],
            "rows": [row.to_dict() for row in self.rows],
        }


# cap:ok the rows are cut for display; every open draw is read and its age summed
def build(repos: Repos, *, limit: int = 500) -> DeferralAgingReport:
    """Every unreleased bond draw, oldest first, with the ageing buckets."""
    now = repos.session.clock.now()
    rows: list[DeferralRow] = []
    for raw in repos.billing.open_deferrals_all():
        declaration = repos.declarations.get(text_of(raw, "declaration_id"))
        recorded = parse_instant(text_of(raw, "created_at"))
        rows.append(
            DeferralRow(
                bond=text_of(raw, "bond_reference"),
                declaration=declaration.number,
                trader=repos.traders.get(declaration.trader_id).code,
                amount=Money(int_of(raw, "amount_cents")),
                days_held=(
                    day_of(now, repos.session.timezone) - day_of(recorded, repos.session.timezone)
                ).days,
                recorded_at=recorded,
            )
        )
    rows.sort(key=lambda row: (-row.days_held, row.declaration))
    rows = rows[:limit]
    buckets = tuple(
        BucketTotal(
            bucket=label,
            draws=sum(1 for row in rows if row.bucket == label),
            amount=Money(sum(row.amount.cents for row in rows if row.bucket == label)),
        )
        for label, _ceiling in BUCKETS
    )
    return DeferralAgingReport(as_of=now, rows=tuple(rows), buckets=buckets)


__all__ = ["BUCKETS", "BucketTotal", "DeferralAgingReport", "DeferralRow", "build"]
