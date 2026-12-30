"""Draft declarations that look like two halves of one consignment.

Two invoices for the same arrival is an ordinary week for a broker, and the second one often gets
its own declaration before anyone notices. Those drafts are not wrong, only duplicated, and the
cost of not noticing is a second lodgement fee, a second set of documents and a shipment whose
duty was worked out twice. This report is the list `declaration merge` acts on: every shipment
carrying more than one draft, with the lines and the declared value on each, so the pair to fold
together is obvious before lodgement rather than after.

Only drafts are considered. A lodged declaration has already been charged, and a discarded one is
gone; both are other reports' business.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["DraftGroup", "MergeCandidates", "build"]


@dataclass
class DraftGroup:
    """One shipment's open drafts, with the numbers a merge decision needs."""

    shipment_id: str
    shipment: str
    trader: str
    drafts: list[dict[str, Any]] = field(default_factory=list)

    @property
    def declared(self) -> Money:
        return Money(sum(int(row["declared_cents"]) for row in self.drafts))

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.shipment,
            "trader": self.trader,
            "drafts": self.drafts,
            "count": len(self.drafts),
            "declared": self.declared.format(symbol="$"),
        }


class MergeCandidates:
    """Every shipment with more than one draft declaration."""

    def __init__(self, groups: list[DraftGroup]) -> None:
        self.groups = groups

    @property
    def drafts(self) -> int:
        return sum(len(group.drafts) for group in self.groups)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipments": len(self.groups),
            "drafts": self.drafts,
            "spare": self.drafts - len(self.groups),
            "rows": [group.to_dict() for group in self.groups],
        }


def _declared(repos: Repos, declaration: Declaration) -> tuple[int, int]:
    """The declared value of a draft in cents, and how many lines carry it."""
    lines = repos.declarations.lines(declaration.id)
    cents = sum(line.unit_price.cents * line.quantity.milli // 1000 for line in lines)
    return cents, len(lines)


def build(repos: Repos, *, limit: int | None = None) -> MergeCandidates:
    """Group the open drafts by shipment, keeping the shipments that hold more than one."""
    drafts = repos.declarations.all(DeclarationFilter(state=DeclarationState.DRAFT, limit=limit))
    by_shipment: dict[str, list[Declaration]] = defaultdict(list)
    for declaration in drafts:
        by_shipment[declaration.shipment_id].append(declaration)
    groups: list[DraftGroup] = []
    for shipment_id, members in by_shipment.items():
        if len(members) < 2:
            continue
        shipment = repos.shipments.get(shipment_id)
        trader = repos.traders.get(members[0].trader_id)
        group = DraftGroup(shipment_id=shipment_id, shipment=shipment.reference, trader=trader.code)
        for declaration in sorted(members, key=lambda row: row.number):
            cents, lines = _declared(repos, declaration)
            group.drafts.append(
                {
                    "declaration": declaration.number,
                    "lines": lines,
                    "currency": declaration.currency,
                    "declared_cents": cents,
                    "declared": Money(cents).format(symbol="$"),
                    "created_at": declaration.created_at.isoformat(),
                }
            )
        groups.append(group)
    groups.sort(key=lambda group: (-len(group.drafts), group.shipment))
    return MergeCandidates(groups)
