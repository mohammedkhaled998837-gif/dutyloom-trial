"""Every recovery, one per line, with the debt it came back for.

A recovery is money that arrived for a balance the broker had already given up on. The
trend report counts them by month and the write-off report counts them by trader; neither
lists them, and a reconciliation needs the individual movements: which declaration, which
write-off, how much, when, and who took the money.

The list is read from the audit trail, because a recovery is a movement recorded on the
write-off it came against and has no table of its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.store.audit_repo import AuditFilter


@dataclass(frozen=True)
class RecoveryLine:
    """One recovery, with the declaration and trader it belongs to."""

    write_off_id: str
    declaration: str
    trader: str
    amount: Money
    at: datetime
    actor: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "write_off": self.write_off_id,
            "declaration": self.declaration,
            "trader": self.trader,
            "amount": self.amount.format(symbol="$"),
            "at": self.at.isoformat(),
            "actor": self.actor,
        }


@dataclass(frozen=True)
class TraderRecoveries:
    """One trader's money that came back after being given up."""

    trader: str
    count: int
    total: Money
    last_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "count": self.count,
            "total": self.total.format(symbol="$"),
            "last_at": self.last_at.isoformat() if self.last_at else None,
        }


@dataclass(frozen=True)
class RecoveryReport:
    """The recoveries in a window, oldest first, with the total behind them."""

    lines: tuple[RecoveryLine, ...]
    since: datetime | None
    until: datetime | None
    traders: tuple[TraderRecoveries, ...] = ()

    @property
    def total(self) -> Money:
        return Money(sum(line.amount.cents for line in self.lines))

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": self.since.isoformat() if self.since else None,
            "until": self.until.isoformat() if self.until else None,
            "count": len(self.lines),
            "total": self.total.format(symbol="$"),
            "traders": [row.to_dict() for row in self.traders],
        }


def by_trader(lines: tuple[RecoveryLine, ...] | list[RecoveryLine]) -> tuple[TraderRecoveries, ...]:
    """Fold the recoveries per trader, the largest total first.

    A recovery is the one piece of good news in a report about money that was given up, and per
    trader it answers a different question from the total: whose debt turned out to be
    collectable after all. That is worth knowing before the next credit decision on the same
    account, and it is the reason the write-off was not the end of the story.
    """
    buckets: dict[str, list[RecoveryLine]] = {}
    for line in lines:
        buckets.setdefault(line.trader, []).append(line)
    rows = [
        TraderRecoveries(
            trader=trader,
            count=len(members),
            total=Money(sum(member.amount.cents for member in members)),
            last_at=max((member.at for member in members), default=None),
        )
        for trader, members in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.total.cents, row.trader)))


def build(repos: Repos, *, since: datetime | None = None, until: datetime | None = None) -> RecoveryReport:
    """Every recovery in the window, with the debt it came back for."""
    events = repos.audit.all(AuditFilter(entity="write_off", since=since, limit=None))
    lines: list[RecoveryLine] = []
    for event in events:
        if event.action != "recover":
            continue
        if until is not None and event.at > until:
            continue
        amount = event.payload.get("amount_cents")
        if not isinstance(amount, int):
            continue
        written = repos.write_offs.get(event.entity_id)
        assessment = repos.assessments.get(written.assessment_id)
        declaration = repos.declarations.get(assessment.declaration_id)
        trader = repos.traders.get(written.trader_id)
        lines.append(
            RecoveryLine(
                write_off_id=written.id,
                declaration=declaration.number,
                trader=trader.code,
                amount=Money(amount),
                at=event.at,
                actor=event.actor,
            )
        )
    lines.sort(key=lambda line: line.at)
    ordered = tuple(lines)
    return RecoveryReport(lines=ordered, since=since, until=until, traders=by_trader(ordered))


__all__ = [
    "RecoveryLine",
    "RecoveryReport",
    "TraderRecoveries",
    "build",
    "by_trader",
]
