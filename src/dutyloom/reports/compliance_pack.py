"""One consignment's three risk checks and its readiness, in a single answer.

Price, classification and origin are three ways the same mistake shows up: a line that does not
match what the goods have always been. They are read together because the decision they feed is
one decision - lodge this consignment or look at it first - and a broker should not have to run
three reports and hold the answers in their head.

The pack is a summary, not a replacement: it names the counts and the flagged lines for the drafts
on the shipment, and it carries the readiness list per draft, so a consignment that is not ready
says so here rather than at the lodgement window.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.reports import classification_check, origin_check, price_check
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["CompliancePack", "build"]


@dataclass
class CompliancePack:
    """What the three checks found on one shipment, and whether its drafts are ready."""

    shipment: str
    drafts: list[str] = field(default_factory=list)
    price: list[dict[str, Any]] = field(default_factory=list)
    classification: list[dict[str, Any]] = field(default_factory=list)
    origin: list[dict[str, Any]] = field(default_factory=list)
    unready: list[str] = field(default_factory=list)

    @property
    def flagged(self) -> int:
        return len(self.price) + len(self.classification) + len(self.origin)

    @property
    def clear(self) -> bool:
        return self.flagged == 0 and not self.unready

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.shipment,
            "drafts": self.drafts,
            "flagged": self.flagged,
            "clear": self.clear,
            "unready": self.unready,
            "price": self.price,
            "classification": self.classification,
            "origin": self.origin,
        }


def build(
    repos: Repos,
    *,
    reference: str,
    threshold_bp: int = 2500,
    min_samples: int = classification_check.MIN_SAMPLES,
) -> CompliancePack:
    """Run the three checks and the readiness list for every draft on the shipment."""
    shipment = repos.shipments.require_by_reference(reference.strip())
    drafts = repos.declarations.all(
        DeclarationFilter(shipment_id=shipment.id, state=DeclarationState.DRAFT, limit=None)
    )
    pack = CompliancePack(shipment=shipment.reference, drafts=[row.number for row in drafts])
    if not drafts:
        return pack
    numbers = set(pack.drafts)
    pack.price = _only(
        price_check.build(repos, threshold_bp=threshold_bp, min_samples=min_samples).to_dict()["rows"],
        numbers,
    )
    pack.classification = _only(
        classification_check.build(repos, min_samples=min_samples).to_dict()["rows"], numbers
    )
    pack.origin = _only(origin_check.build(repos, min_samples=min_samples).to_dict()["rows"], numbers)
    service = DeclarationService(repos)
    for declaration in drafts:
        if not service.checks(declaration.id).ready:
            pack.unready.append(declaration.number)
    return pack


def _only(rows: Any, numbers: set[str]) -> list[dict[str, Any]]:
    """Keep the rows about this shipment's drafts."""
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get("declaration") in numbers]
