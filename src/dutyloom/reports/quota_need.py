"""Quota the open drafts would need if they were all lodged today.

Burning quota is measured after the fact; the useful question is asked before. Every draft on the
book is a claim the broker intends to make on a quota, and the room left in that quota is what
decides whether the month's work can be lodged at all. A heading that needs more than it has is
not an error yet - the drafts are not lodged - but it is the thing to fix while there is still
time to ask for an extension.

The projection is deliberately simple: each draft's line quantity against the quota open for its
heading on the day, added up per quota. Nothing is reserved, so two drafts claiming the same room
are both counted, which is exactly the double-booking this report exists to reveal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.quantity import Quantity
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["QuotaNeed", "build"]


@dataclass
class NeedRow:
    """One quota, what the open drafts would take from it, and the room left."""

    quota_id: str
    heading: str
    required: Quantity
    available: Quantity
    drafts: list[str] = field(default_factory=list)

    @property
    def shortfall(self) -> Quantity:
        return Quantity(max(0, self.required.milli - self.available.milli))

    @property
    def short(self) -> bool:
        return self.shortfall.milli > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "quota": self.quota_id,
            "heading": self.heading,
            "required": self.required.format(),
            "available": self.available.format(),
            "shortfall": self.shortfall.format(),
            "short": self.short,
            "drafts": sorted(self.drafts),
        }


@dataclass
class QuotaNeed:
    """Every quota the open drafts would draw on, short ones first."""

    rows: list[NeedRow] = field(default_factory=list)
    drafts: int = 0

    @property
    def short_headings(self) -> list[str]:
        return [row.heading for row in self.rows if row.short]

    def to_dict(self) -> dict[str, Any]:
        return {
            "drafts": self.drafts,
            "quotas": len(self.rows),
            "short_headings": self.short_headings,
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, as_of: date | None = None, limit: int | None = None) -> QuotaNeed:
    """Add up what the open drafts would take from each quota open today."""
    today = as_of or repos.today()
    drafts = repos.declarations.all(DeclarationFilter(state=DeclarationState.DRAFT, limit=limit))
    needs: dict[str, NeedRow] = {}
    for declaration in drafts:
        for line in repos.declarations.lines(declaration.id):
            quota = repos.quotas.open_for_heading(line.heading_id, today)
            if quota is None:
                continue
            row = needs.get(quota.id)
            if row is None:
                heading = repos.tariff.get(line.heading_id)
                row = NeedRow(
                    quota_id=quota.id,
                    heading=heading.code,
                    required=Quantity.zero(),
                    available=Quantity(max(0, quota.limit_quantity.milli - quota.used_quantity.milli)),
                )
                needs[quota.id] = row
            row.required = Quantity(row.required.milli + line.quantity.milli)
            if declaration.number not in row.drafts:
                row.drafts.append(declaration.number)
    rows = sorted(needs.values(), key=lambda row: (-row.shortfall.milli, row.heading))
    return QuotaNeed(rows=rows, drafts=len(drafts))
