"""Aging as a matrix: which client owes how much, and for how long.

The aging report answers "how much is outstanding in each bucket" and the exposure report
answers "what does each trader owe". A collections meeting needs both at once: the buckets
as columns and the clients as rows, so the question "who is thirty days late and by how
much" has an answer on one line.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import aging


@dataclass(frozen=True)
class TraderAging:
    """One trader's balance, split by how late it is."""

    trader: str
    buckets: dict[str, Money]
    total: Money
    oldest_days: int

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"trader": self.trader, "total": self.total.format(symbol="$")}
        for label, amount in self.buckets.items():
            payload[label] = amount.format(symbol="$")
        payload["oldest_days"] = self.oldest_days
        return payload


@dataclass(frozen=True)
class AgingMatrix:
    """Every trader with something outstanding, the largest first."""

    labels: tuple[str, ...]
    rows: tuple[TraderAging, ...]

    @property
    def totals(self) -> dict[str, Money]:
        running = {label: Money.zero() for label in self.labels}
        for row in self.rows:
            for label, amount in row.buckets.items():
                running[label] = Money(running[label].cents + amount.cents)
        return running

    def to_dict(self) -> dict[str, Any]:
        return {
            "buckets": list(self.labels),
            "traders": len(self.rows),
            "totals": {label: amount.format(symbol="$") for label, amount in self.totals.items()},
            "grand_total": Money(sum(row.total.cents for row in self.rows)).format(symbol="$"),
        }


def build(repos: Repos, *, trader_id: str | None = None) -> AgingMatrix:
    """The aging buckets as columns and the traders as rows."""
    labels = tuple(label for label, _, _ in aging.BUCKETS)
    report = aging.build(repos, trader_id=trader_id)
    by_trader: dict[str, dict[str, Money]] = {}
    oldest: dict[str, int] = {}
    for row in report.rows:
        bucket = aging.bucket_for(row.age_days)
        columns = by_trader.setdefault(row.trader_code, {label: Money.zero() for label in labels})
        columns[bucket] = Money(columns[bucket].cents + row.balance.cents)
        oldest[row.trader_code] = max(oldest.get(row.trader_code, 0), row.age_days)
    rows = [
        TraderAging(
            trader=code,
            buckets=columns,
            total=Money(sum(amount.cents for amount in columns.values())),
            oldest_days=oldest.get(code, 0),
        )
        for code, columns in by_trader.items()
    ]
    rows.sort(key=lambda row: row.total.cents, reverse=True)
    return AgingMatrix(labels=labels, rows=tuple(rows))


__all__ = ["AgingMatrix", "TraderAging", "build"]
