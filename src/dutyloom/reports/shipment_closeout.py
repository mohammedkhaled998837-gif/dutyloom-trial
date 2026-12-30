"""Which consignments can be closed today, and what is keeping the rest open.

A shipment stops being the broker's problem when the last declaration on it has cleared, and
the desk closes them in a batch at the end of the day rather than one at a time as each
declaration is released. Read as a list, the close rule answers which ones are ready and which
ones are still waiting, with the reason named - so the end of the day is one pass instead of a
refusal per shipment.

Nothing here is a second copy of the rule: every row asks the same question ``shipment
closable`` asks, so a shipment the queue calls ready cannot be refused when it is closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.domain.shipments import ShipmentService
from dutyloom.spec.common import int_of
from dutyloom.spec.enums import ShipmentStatus
from dutyloom.store.shipments_repo import ShipmentFilter


@dataclass(frozen=True)
class CloseoutRow:
    """One consignment, and whether it can be closed now."""

    shipment: str
    trader: str
    status: str
    arrived_on: str
    days_since_arrival: int
    open_declarations: int
    closable: bool
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.shipment,
            "trader": self.trader,
            "status": self.status,
            "arrived_on": self.arrived_on,
            "days_since_arrival": self.days_since_arrival,
            "open_declarations": self.open_declarations,
            "closable": self.closable,
            "reasons": list(self.reasons),
        }


@dataclass(frozen=True)
class CloseoutReport:
    """The consignments that can be closed and the ones still waiting."""

    ready: tuple[CloseoutRow, ...]
    waiting: tuple[CloseoutRow, ...]

    @property
    def shipments(self) -> int:
        return len(self.ready) + len(self.waiting)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipments": self.shipments,
            "ready": len(self.ready),
            "waiting": len(self.waiting),
            "ready_rows": [row.to_dict() for row in self.ready],
            "waiting_rows": [row.to_dict() for row in self.waiting],
            "rows": [row.to_dict() for row in self.ready + self.waiting],
        }


def build(repos: Repos, *, limit: int | None = None) -> CloseoutReport:
    """Ask the close rule about every arrived consignment still open in the book."""
    service = ShipmentService(repos)
    today = repos.today()
    ready: list[CloseoutRow] = []
    waiting: list[CloseoutRow] = []
    for shipment in repos.shipments.all(ShipmentFilter(status=ShipmentStatus.ARRIVED, limit=limit)):
        answer = service.closable(shipment.id)
        row = CloseoutRow(
            shipment=shipment.reference,
            trader=repos.traders.get(shipment.trader_id).code,
            status=shipment.status.value,
            arrived_on=day_of(shipment.arrival_at, repos.session.timezone).isoformat(),
            days_since_arrival=(today - day_of(shipment.arrival_at, repos.session.timezone)).days,
            open_declarations=int_of(answer, "open_declarations"),
            closable=bool(answer["closable"]),
            reasons=tuple(str(reason) for reason in cast(list[object], answer["reasons"])),
        )
        (ready if row.closable else waiting).append(row)
    ready.sort(key=lambda row: (-row.days_since_arrival, row.shipment))
    waiting.sort(key=lambda row: (-row.days_since_arrival, row.shipment))
    return CloseoutReport(ready=tuple(ready), waiting=tuple(waiting))
