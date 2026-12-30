"""What lodging every draft on one shipment would cost, in one place.

A consignment is lodged as a set of declarations, and the decision to lodge is made once for the
shipment: the client wants one number, the broker wants to know that no draft in the set will be
refused, and the quota position is shared across the whole arrival. Reading that draft by draft
means asking the same question five times and adding the answers by hand.

So this walks the shipment's drafts, runs the same preview the single lodge runs, and adds them up.
A draft that would be refused is listed with the reason rather than dropped, because a total that
silently leaves one out is worse than no total.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.lodgement_preview import LodgementPreview
from dutyloom.money import Money
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["ConsignmentPreview", "build"]


@dataclass
class ConsignmentPreview:
    """One shipment's drafts, what lodging each would charge, and the total."""

    shipment: str
    drafts: list[dict[str, Any]] = field(default_factory=list)
    charge_cents: int = 0
    short_headings: list[str] = field(default_factory=list)

    @property
    def would_lodge(self) -> bool:
        return bool(self.drafts) and all(row["would_lodge"] for row in self.drafts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.shipment,
            "drafts": len(self.drafts),
            "would_lodge": self.would_lodge,
            "charge": Money(self.charge_cents).format(symbol="$"),
            "short_headings": sorted(set(self.short_headings)),
            "rows": self.drafts,
        }


def build(repos: Repos, *, reference: str, as_of: date | None = None) -> ConsignmentPreview:
    """Preview every draft on the shipment named by its reference."""
    shipment = repos.shipments.require_by_reference(reference.strip())
    previewer = LodgementPreview(repos, as_of=as_of)
    result = ConsignmentPreview(shipment=shipment.reference)
    drafts = repos.declarations.all(
        DeclarationFilter(shipment_id=shipment.id, state=DeclarationState.DRAFT, limit=None)
    )  # cap:ok the drafts are read whole; the charge is a sum of all of them
    for declaration in drafts:
        preview = previewer.preview(declaration.id)
        charge = preview.charge.get("totals", {})
        cents = _cents(charge)
        result.charge_cents += cents
        result.short_headings.extend(row.heading for row in preview.quota if row.short)
        result.drafts.append(
            {
                "declaration": declaration.number,
                "would_lodge": preview.to_dict()["would_lodge"],
                "ready": preview.ready,
                "charge": Money(cents).format(symbol="$"),
                "quota": [row.to_dict() for row in preview.quota],
            }
        )
    return result


def _cents(totals: dict[str, Any]) -> int:
    """Read the charge total back as cents, whatever the quote rendered."""
    total = totals.get("total")
    if isinstance(total, str):
        return Money.parse(total.replace("$", "").replace(",", "")).cents
    return 0
