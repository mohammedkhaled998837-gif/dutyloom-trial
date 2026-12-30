"""Recording a shipment, and moving its arrival when the vessel is late.

A shipment's arrival date is a fact the broker does not control and a date the whole file hangs
on: the lodgement window, the hold review, the deadlines report. A late vessel is therefore an
edit to the record, not a new shipment, and it is refused once the goods have arrived - after
that the date is history, and the declarations against it were lodged on it.
"""

from __future__ import annotations

from dutyloom.clock import parse_instant
from dutyloom.domain.context import Repos
from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.spec.enums import ShipmentStatus
from dutyloom.spec.shipments import Shipment
from dutyloom.store.audit_repo import AuditFilter
from dutyloom.store.declarations_repo import DeclarationFilter


class ShipmentService:
    """Reads shipments and moves their arrival."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def reschedule(self, shipment_id: str, *, arrival: str) -> Shipment:
        """Move a shipment's arrival, refusing one that has already arrived."""
        shipment = self.repos.shipments.get(shipment_id)
        if shipment.status is ShipmentStatus.ARRIVED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this shipment has already arrived, so its arrival date is history",
                details={"shipment": shipment.reference},
            )
        moment = parse_instant(arrival)
        if moment == shipment.arrival_at:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "that is the arrival already recorded",
                details={"shipment": shipment.reference},
            )
        return self.repos.shipments.set_arrival(shipment.id, moment)

    def declarations(self, shipment_id: str) -> dict[str, object]:
        """The declarations raised against one consignment, with what each is worth.

        A shipment is cleared only when every declaration against it is released, so the desk
        asks which ones are still open and what they come to. The state is the one that matters
        - draft and lodged are work, assessed and paid are money, released is done - and the
        total is the current assessment where there is one.
        """
        shipment = self.repos.shipments.get(shipment_id)
        declarations = self.repos.declarations.all(DeclarationFilter(shipment_id=shipment.id, limit=None))
        rows = []
        open_states = {"draft", "lodged", "assessed", "on_hold", "amended"}
        outstanding = Money.zero()
        for declaration in declarations:
            assessment = self.repos.assessments.current_for_declaration(declaration.id)
            total = assessment.total if assessment is not None else Money.zero()
            if declaration.state.value in open_states and assessment is not None:
                outstanding = outstanding + Money(self.repos.assessments.remaining_cents(assessment.id))
            rows.append(
                {
                    "number": declaration.number,
                    "state": declaration.state.value,
                    "currency": declaration.currency,
                    "total": total.format(symbol="$"),
                    "open": declaration.state.value in open_states,
                }
            )
        return {
            "shipment": shipment.reference,
            "status": shipment.status.value,
            "declarations": len(rows),
            "open": sum(1 for row in rows if row["open"]),
            "outstanding": outstanding.format(symbol="$"),
            "rows": rows,
        }

    def manifest(self, shipment_id: str) -> dict[str, object]:
        """What is actually on the consignment, folded by heading.

        The shipment row says a vessel is coming; the manifest says what is in it. A broker
        needs it at the port, and the trader needs it before that: quantity and value by
        heading, and a line per declaration so the totals can be traced back to the paper.
        """
        shipment = self.repos.shipments.get(shipment_id)
        declarations = self.repos.declarations.all(DeclarationFilter(shipment_id=shipment.id, limit=None))
        quantity_by_heading: dict[str, int] = {}
        value_by_heading: dict[str, Money] = {}
        description_by_heading: dict[str, str] = {}
        per_declaration: list[dict[str, object]] = []
        total_value = Money.zero()
        for declaration in declarations:
            lines = self.repos.declarations.lines(declaration.id)
            declaration_value = Money.zero()
            for line in lines:
                heading = self.repos.tariff.get(line.heading_id)
                extended = line.extended_value
                declaration_value = declaration_value + extended
                quantity_by_heading[heading.code] = (
                    quantity_by_heading.get(heading.code, 0) + line.quantity.milli
                )
                value_by_heading[heading.code] = value_by_heading.get(heading.code, Money.zero()) + extended
                description_by_heading[heading.code] = heading.description
            total_value = total_value + declaration_value
            per_declaration.append(
                {
                    "number": declaration.number,
                    "state": declaration.state.value,
                    "lines": len(lines),
                    "value": declaration_value.format(symbol="$"),
                }
            )
        rows = [
            {
                "heading": code,
                "description": description_by_heading.get(code, ""),
                "quantity": Quantity(quantity_by_heading[code]).format(),
                "value": value_by_heading[code].format(symbol="$"),
            }
            for code in sorted(quantity_by_heading)
        ]
        return {
            "shipment": shipment.reference,
            "trader": self.repos.traders.get(shipment.trader_id).code,
            "arrival_at": shipment.arrival_at.isoformat(),
            "status": shipment.status.value,
            "declarations": per_declaration,
            "headings": len(rows),
            "value_total": total_value.format(symbol="$"),
            "rows": rows,
        }

    def history(self, shipment_id: str, *, limit: int | None = None) -> dict[str, object]:
        """Everything that happened to one consignment, oldest first.

        A shipment's arrival moves when the vessel is late, its status moves when the goods
        land and clear, and it can be cancelled outright. The row shows where it stands; the
        trail shows the moves, which is what a demurrage argument or a trader's question about
        a delayed consignment turns on.
        """
        shipment = self.repos.shipments.get(shipment_id)
        events = self.repos.audit.all(AuditFilter(entity="shipment", entity_id=shipment.id, limit=limit))
        declarations = self.repos.declarations.all(DeclarationFilter(shipment_id=shipment.id, limit=None))
        return {
            "shipment": shipment.reference,
            "status": shipment.status.value,
            "trader": self.repos.traders.get(shipment.trader_id).code,
            "arrival_at": shipment.arrival_at.isoformat(),
            "cancelled_at": shipment.cancelled_at.isoformat() if shipment.cancelled_at else None,
            "declarations": [
                {"number": declaration.number, "state": declaration.state.value}
                for declaration in declarations
            ],
            "events": [
                {"at": event.at.isoformat(), "action": event.action, "actor": event.actor}
                for event in sorted(events, key=lambda item: item.at)
            ],
            "event_count": len(events),
        }

    def cancel(self, shipment_id: str, *, reason: str) -> Shipment:
        """Record that a consignment is not coming, once nothing is riding on it.

        A cancelled order, goods returned to the shipper, a vessel that will not sail: the
        consignment stops being something to wait for. It leaves the arrivals queue and the
        stuck-consignment report on its own, because both ask about expected and arrived
        shipments, and that is the point of recording it rather than deleting the row - the
        file still has to show what was expected and why it never came.

        A declaration still open against it is the reason to refuse: cancelling the shipment
        under a lodged declaration would leave the goods cleared against a journey that never
        happened, so the declarations are withdrawn first.
        """
        note = require_reason(
            reason,
            message="cancelling a shipment needs a reason: the file has to say why it never came",
            **{"shipment": shipment_id},
        )
        shipment = self.repos.shipments.get(shipment_id)
        if shipment.status is ShipmentStatus.ARRIVED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this shipment has already arrived, so it cannot be cancelled",
                details={"shipment": shipment.reference},
            )
        if shipment.is_cancelled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this shipment is already cancelled",
                details={"shipment": shipment.reference},
            )
        open_declarations = self.repos.shipments.open_declaration_count(shipment.id)
        if open_declarations:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "declarations are still open against this shipment; withdraw them first",
                details={"shipment": shipment.reference, "open_declarations": open_declarations},
            )
        return self.repos.shipments.cancel(shipment.id, note)

    def close(self, shipment_id: str) -> Shipment:
        """Close a shipment once everything on it has cleared.

        A shipment is a physical thing the broker stops carrying when the last declaration on
        it is released or withdrawn: nothing is left to chase, and leaving it open keeps it in
        every arrivals and stuck-consignment queue. Closing is therefore a statement about the
        whole consignment, and it is refused while a single declaration on it is still open -
        the goods are not out yet, whatever the file looks like.

        A shipment that has not arrived cannot be closed: there is nothing to have cleared.
        """
        shipment = self.repos.shipments.get(shipment_id)
        if shipment.is_cancelled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this shipment was cancelled, so there is nothing to close",
                details={"shipment": shipment.reference},
            )
        if shipment.status is ShipmentStatus.CLOSED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this shipment is already closed",
                details={"shipment": shipment.reference},
            )
        if not shipment.has_arrived and shipment.status is not ShipmentStatus.CLEARED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this shipment has not arrived yet, so it cannot be closed",
                details={"shipment": shipment.reference, "status": shipment.status.value},
            )
        open_declarations = self.repos.shipments.open_declaration_count(shipment.id)
        if open_declarations:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "declarations on this shipment are still open; release or withdraw them first",
                details={"shipment": shipment.reference, "open_declarations": open_declarations},
            )
        return self.repos.shipments.set_status(shipment.id, ShipmentStatus.CLOSED)

    def reopen(self, shipment_id: str, *, reason: str) -> Shipment:
        """Put a closed shipment back in the book when it was closed too early.

        Closing is a statement that the consignment is finished, and a statement made too
        early is worse than not made: the shipment leaves the arrivals queue while a
        declaration on it is still to be written, and nothing else in the book will ask about
        it again. A reopening therefore needs the words that explain it, and it puts the
        shipment back at arrived - the state close requires - rather than guessing at what it
        was before.

        Only a closed shipment reopens. A cancelled one never came, and one that is still open
        was never closed.
        """
        note = require_reason(
            reason,
            message="reopening a shipment needs a reason: the file has to say why it came back",
            **{"shipment": shipment_id},
        )
        shipment = self.repos.shipments.get(shipment_id)
        if shipment.status is not ShipmentStatus.CLOSED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "only a closed shipment can be reopened",
                details={"shipment": shipment.reference, "status": shipment.status.value},
            )
        return self.repos.shipments.reopen(shipment.id, note)

    def closable(self, shipment_id: str) -> dict[str, object]:
        """Whether a shipment can be closed now, and what is stopping it.

        The same rules as :meth:`close`, read as an answer rather than a refusal: a broker
        looking at a consignment wants to know what is still open on it before they try.
        """
        shipment = self.repos.shipments.get(shipment_id)
        open_declarations = self.repos.shipments.open_declaration_count(shipment.id)
        reasons: list[str] = []
        if shipment.is_cancelled:
            reasons.append("the shipment was cancelled")
        elif shipment.status is ShipmentStatus.CLOSED:
            reasons.append("the shipment is already closed")
        elif not shipment.has_arrived and shipment.status is not ShipmentStatus.CLEARED:
            reasons.append(f"the shipment is {shipment.status.value}, so it has not arrived")
        if open_declarations:
            reasons.append(f"{open_declarations} declaration(s) are still open")
        return {
            "shipment": shipment.reference,
            "status": shipment.status.value,
            "open_declarations": open_declarations,
            "closable": not reasons,
            "reasons": reasons,
        }


__all__ = ["ShipmentService"]
