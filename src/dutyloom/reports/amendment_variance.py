"""What each amendment did to the money, and why.

An amendment is a second attempt at the same declaration, and the client's question is always the
same one: the charge moved, by how much, and what changed to move it. The assessment versions hold
the money - each version's total is the charge as it stood - and the audit trail holds the reason
the broker gave when the amendment was opened. Read together they answer the question without
anyone reconstructing it from memory.

The report is about movement, so a declaration with one version is not in it: nothing moved. A
declaration whose second version came out the same is in it, because "the amendment changed
nothing" is an answer a broker may need to give.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.store.audit_repo import AuditFilter
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["AmendmentVariance", "Movement", "build"]

#: How many declarations the report reads when no window is given. An amendment is rare
#: relative to the book, so this is a reading budget rather than a page size.
DEFAULT_LIMIT = 2000


@dataclass
class Movement:
    """One amended declaration: what it was charged, what it is charged now, and why."""

    declaration: str
    trader: str
    versions: int
    before: Money
    after: Money
    reason: str

    @property
    def delta(self) -> Money:
        return Money(self.after.cents - self.before.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "versions": self.versions,
            "before": self.before.format(symbol="$"),
            "after": self.after.format(symbol="$"),
            "delta": self.delta.format(symbol="$"),
            "direction": "up" if self.delta.cents > 0 else ("down" if self.delta.cents < 0 else "flat"),
            "reason": self.reason,
        }


@dataclass
class AmendmentVariance:
    """Every amendment in the window, the reasons behind them, and the money they moved."""

    movements: list[Movement] = field(default_factory=list)

    @property
    def amended(self) -> int:
        return len(self.movements)

    @property
    def raised_cents(self) -> int:
        return sum(row.delta.cents for row in self.movements if row.delta.cents > 0)

    @property
    def lowered_cents(self) -> int:
        return sum(-row.delta.cents for row in self.movements if row.delta.cents < 0)

    def _by(self, key: str) -> list[dict[str, Any]]:
        buckets: dict[str, list[Movement]] = {}
        for row in self.movements:
            buckets.setdefault(getattr(row, key), []).append(row)
        rows = []
        for name, members in buckets.items():
            rows.append(
                {
                    key: name,
                    "amendments": len(members),
                    "raised": Money(sum(m.delta.cents for m in members if m.delta.cents > 0)).format(
                        symbol="$"
                    ),
                    "lowered": Money(sum(-m.delta.cents for m in members if m.delta.cents < 0)).format(
                        symbol="$"
                    ),
                    "net_cents": sum(m.delta.cents for m in members),
                }
            )
        rows.sort(key=lambda row: -abs(_cents(row)))
        return rows

    def to_dict(self, *, top: int = 20) -> dict[str, Any]:
        return {
            "amended": self.amended,
            "raised": Money(self.raised_cents).format(symbol="$"),
            "lowered": Money(self.lowered_cents).format(symbol="$"),
            "net": Money(self.raised_cents - self.lowered_cents).format(symbol="$"),
            "by_reason": self._by("reason"),
            "by_trader": self._by("trader"),
            "rows": [row.to_dict() for row in self.movements[:top]],
        }


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    trader_id: str | None = None,
    limit: int = DEFAULT_LIMIT,
) -> AmendmentVariance:
    """Read every amended declaration in the window and what its versions did to the charge."""
    report = AmendmentVariance()
    declarations = repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=limit))
    for current in declarations:
        declaration = repos.declarations.before(current, until)
        if declaration.void_reason is not None:
            continue
        versions = repos.assessments.versions(declaration.id)
        if until is not None:
            versions = [version for version in versions if version.created_at < until]
        if len(versions) < 2:
            continue
        if since is not None and versions[-1].created_at < since:
            continue
        report.movements.append(
            Movement(
                declaration=declaration.number,
                trader=repos.traders.get(declaration.trader_id).code,
                versions=len(versions),
                before=versions[0].total,
                after=versions[-1].total,
                reason=_reason(repos, declaration.id, until=until),
            )
        )
    report.movements.sort(key=lambda row: -abs(row.delta.cents))
    return report


def _reason(repos: Repos, declaration_id: str, *, until: datetime | None = None) -> str:
    """The last reason given when this declaration was amended, or a plain fallback."""
    events = repos.audit.all(
        AuditFilter(
            entity="declaration", entity_id=declaration_id, action="transition", until=until, limit=None
        )
    )
    for event in events:
        if str(event.payload.get("to") or "") != "amended":
            continue
        reason = str(event.payload.get("reason") or "").strip()
        if reason:
            return reason
    return "no reason recorded"


def _cents(row: dict[str, Any]) -> int:
    """The net movement of a bucket, for ordering without re-parsing the rendered money."""
    value = row.get("net_cents")
    return value if isinstance(value, int) else 0
