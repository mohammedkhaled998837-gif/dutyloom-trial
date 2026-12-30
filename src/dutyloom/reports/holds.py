"""Declarations held for inspection, and how long they have waited.

A hold is the one state in this ledger that stops work without stopping the clock: the
goods sit, the charge stays, and the broker is answerable for both. The exceptions report
lists a hold as one line among many; this one is only about the holds, with the age that
says which of them has been forgotten.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from dutyloom.clock import day_of, elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.reports.write_offs import reason_of
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter


@dataclass(frozen=True)
class HoldLine:
    """One held declaration."""

    declaration: str
    trader: str
    reason: str
    resume_state: str
    age_days: int
    outstanding: Money
    review_by: date | None = None
    overdue_days: int = 0

    @property
    def is_overdue(self) -> bool:
        return self.overdue_days > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "reason": self.reason,
            "resume_state": self.resume_state,
            "age_days": self.age_days,
            "outstanding": self.outstanding.format(symbol="$"),
            "review_by": self.review_by.isoformat() if self.review_by else None,
            "overdue_days": self.overdue_days,
            "overdue": self.is_overdue,
        }


@dataclass(frozen=True)
class HoldReason:
    """One stated reason for holding goods, and what is stuck behind it."""

    reason: str
    count: int
    oldest_days: int
    overdue: int
    outstanding: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "count": self.count,
            "oldest_days": self.oldest_days,
            "overdue": self.overdue,
            "outstanding": self.outstanding.format(symbol="$"),
        }


@dataclass(frozen=True)
class TraderHolds:
    """One trader's held goods, and what is stuck behind them."""

    trader: str
    count: int
    overdue: int
    oldest_days: int
    outstanding: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "count": self.count,
            "overdue": self.overdue,
            "oldest_days": self.oldest_days,
            "outstanding": self.outstanding.format(symbol="$"),
        }


@dataclass(frozen=True)
class HoldReport:
    """Every hold, the oldest first."""

    lines: tuple[HoldLine, ...]
    as_of: datetime
    reasons: tuple[HoldReason, ...] = ()
    traders: tuple[TraderHolds, ...] = ()

    @property
    def oldest_days(self) -> int:
        return max((line.age_days for line in self.lines), default=0)

    @property
    def at_stake(self) -> Money:
        return Money(sum(line.outstanding.cents for line in self.lines))

    @property
    def overdue(self) -> int:
        return sum(1 for line in self.lines if line.is_overdue)

    @property
    def overdue_at_stake(self) -> Money:
        return Money(sum(line.outstanding.cents for line in self.lines if line.is_overdue))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "held": len(self.lines),
            "oldest_days": self.oldest_days,
            "at_stake": self.at_stake.format(symbol="$"),
            "overdue": self.overdue,
            "overdue_at_stake": self.overdue_at_stake.format(symbol="$"),
            "reasons": [reason.to_dict() for reason in self.reasons],
            "traders": [row.to_dict() for row in self.traders],
        }


def reasons_of(lines: tuple[HoldLine, ...] | list[HoldLine]) -> tuple[HoldReason, ...]:
    """Fold the held declarations by the reason typed on the hold, biggest first.

    The reason is free text on the declaration, so it goes through the write-off fold: case
    and repeated whitespace collapsed, the words otherwise kept. Ten declarations held for
    the same reason are one row here, which is the point - a reason that repeats is a
    process, not ten unlucky consignments. An empty reason keeps its own row.
    """
    buckets: dict[str, list[HoldLine]] = {}
    labels: dict[str, str] = {}
    for line in lines:
        key = reason_of(line.reason)
        labels.setdefault(key, " ".join((line.reason or "").split()) or key)
        buckets.setdefault(key, []).append(line)
    rows = [
        HoldReason(
            reason=labels[key],
            count=len(items),
            oldest_days=max(item.age_days for item in items),
            overdue=sum(1 for item in items if item.is_overdue),
            outstanding=Money(sum(item.outstanding.cents for item in items)),
        )
        for key, items in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.count, -row.outstanding.cents, row.reason)))


def traders_of(lines: tuple[HoldLine, ...] | list[HoldLine]) -> tuple[TraderHolds, ...]:
    """Fold the held declarations by the trader whose goods they are, worst first.

    The reason view says what is stopping the goods and this says whose goods they are, which
    is who gets the call. Sorted by the money stuck rather than the count: one hold on a large
    consignment costs the trader more than three on small ones, and the report is read to
    decide what to deal with first.
    """
    buckets: dict[str, list[HoldLine]] = {}
    for line in lines:
        buckets.setdefault(line.trader, []).append(line)
    rows = [
        TraderHolds(
            trader=trader,
            count=len(items),
            overdue=sum(1 for item in items if item.is_overdue),
            oldest_days=max(item.age_days for item in items),
            outstanding=Money(sum(item.outstanding.cents for item in items)),
        )
        for trader, items in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.outstanding.cents, -row.overdue, row.trader)))


def build(repos: Repos) -> HoldReport:
    """Every declaration on hold, the one held longest first.

    Each line carries the day its hold should have been reviewed by - the held day plus the
    configured review window - and how far past that day it is. A hold that has run past the
    window is not a worse hold; it is a hold nobody has looked at, which is the thing the
    review window exists to catch.
    """
    now = repos.session.clock.now()
    review_days = repos.settings.hold_review_days()
    held = repos.declarations.all(DeclarationFilter(state=DeclarationState.ON_HOLD, limit=None))
    lines: list[HoldLine] = []
    for declaration in held:
        trader = repos.traders.get(declaration.trader_id)
        assessment = repos.assessments.current_for_declaration(declaration.id)
        outstanding = balance_for(repos, assessment).outstanding if assessment else Money.zero()
        since = declaration.held_at or declaration.created_at
        tz = repos.session.timezone
        review_by = day_of(since, tz) + timedelta(days=review_days)
        overdue_days = max(0, (day_of(now, tz) - review_by).days)
        lines.append(
            HoldLine(
                declaration=declaration.number,
                trader=trader.code,
                reason=declaration.hold_reason or "",
                resume_state=(declaration.resume_state or ""),
                age_days=elapsed_days(since, now, tz),
                outstanding=outstanding,
                review_by=review_by,
                overdue_days=overdue_days,
            )
        )
    lines.sort(key=lambda line: line.age_days, reverse=True)
    ordered = tuple(lines)
    return HoldReport(lines=ordered, as_of=now, reasons=reasons_of(ordered), traders=traders_of(ordered))


__all__ = [
    "HoldLine",
    "HoldReason",
    "HoldReport",
    "TraderHolds",
    "build",
    "reasons_of",
    "traders_of",
]
