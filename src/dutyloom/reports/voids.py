"""Declarations that were voided, why, and the duty that will never be collected.

A void is the only way a declaration leaves the book without money: the goods are not
being released and the charge is not being chased. That makes it the report an auditor
reads first - not to find a mistake, but to see whether the reasons repeat. Ten voids for
the same reason are a process problem wearing ten declaration numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports.write_offs import UNSTATED as FOLD_UNSTATED
from dutyloom.reports.write_offs import reason_of as fold_reason
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

UNSTATED = "not stated"


@dataclass(frozen=True)
class VoidLine:
    """One voided declaration."""

    declaration: str
    trader: str
    reason: str
    voided_at: datetime
    days_ago: int
    charge: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "reason": self.reason,
            "voided_at": self.voided_at.isoformat(),
            "days_ago": self.days_ago,
            "charge": self.charge.format(symbol="$"),
        }


@dataclass(frozen=True)
class ReasonBucket:
    """Every void with the same stated reason, and what they add up to."""

    reason: str
    count: int
    charge: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "count": self.count,
            "charge": self.charge.format(symbol="$"),
        }


@dataclass(frozen=True)
class VoidReport:
    """The voids, heaviest first, plus the reasons they were given for."""

    lines: tuple[VoidLine, ...]
    reasons: tuple[ReasonBucket, ...]
    as_of: datetime

    @property
    def count(self) -> int:
        return len(self.lines)

    @property
    def charge(self) -> Money:
        return Money(sum(line.charge.cents for line in self.lines))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "count": self.count,
            "charge": self.charge.format(symbol="$"),
            "reasons": [bucket.to_dict() for bucket in self.reasons],
            "voids": [line.to_dict() for line in self.lines],
        }


def reason_of(declaration: Declaration) -> str:
    """The reason as recorded, or a plain marker when the void said nothing."""
    text = (declaration.void_reason or "").strip()
    return text or UNSTATED


def charge_for(repos: Repos, declaration: Declaration) -> Money:
    """The charge that left the book with the void: its latest assessment's total."""
    versions = repos.assessments.versions(declaration.id)
    if not versions:
        return Money.zero()
    return versions[-1].total


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    limit: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> VoidReport:
    """Every voided declaration, biggest charge first.

    The reasons are grouped across the whole book before ``limit`` trims the individual
    lines, so a short listing still shows the pattern an auditor is looking for. Grouping
    goes through the same fold the write-off reasons use, so ``Inspection`` and
    ``inspection`` are one reason and the first spelling seen is the one displayed; a void
    with no reason keeps its own ``not stated`` row.
    """
    now = repos.session.clock.now()
    declarations = repos.declarations.all(
        DeclarationFilter(state=DeclarationState.VOID, trader_id=trader_id, limit=None)
    )
    lines: list[VoidLine] = []
    totals: dict[str, list[int]] = {}
    labels: dict[str, str] = {}
    for declaration in declarations:
        if since is not None and declaration.updated_at < since:
            continue
        if until is not None and declaration.updated_at >= until:
            continue
        reason = reason_of(declaration)
        key = fold_reason(declaration.void_reason)
        labels.setdefault(key, UNSTATED if key == FOLD_UNSTATED else " ".join(reason.split()))
        charge = charge_for(repos, declaration)
        trader = repos.traders.get(declaration.trader_id)
        lines.append(
            VoidLine(
                declaration=declaration.number,
                trader=trader.code,
                reason=reason,
                voided_at=declaration.updated_at,
                days_ago=elapsed_days(declaration.updated_at, now, repos.session.timezone),
                charge=charge,
            )
        )
        totals.setdefault(key, []).append(charge.cents)
    buckets = tuple(
        ReasonBucket(reason=labels[key], count=len(cents), charge=Money(sum(cents)))
        for key, cents in sorted(totals.items(), key=lambda item: (-sum(item[1]), item[0]))
    )
    lines.sort(key=lambda line: (-line.charge.cents, -line.days_ago, line.declaration))
    if limit is not None:
        lines = lines[: max(1, limit)]
    return VoidReport(lines=tuple(lines), reasons=buckets, as_of=now)
