"""Persistence for shipments."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.spec.enums import ShipmentStatus
from dutyloom.spec.shipments import Shipment, ShipmentDraft
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail

_COLUMNS = (
    "id, reference, trader_id, mode, carrier, vessel, port_code, arrival_at, status, "
    "created_at, updated_at, cancelled_at, cancel_reason"
)


@dataclass(frozen=True)
class ShipmentFilter:
    """The filters a shipment listing accepts."""

    trader_id: str | None = None
    status: ShipmentStatus | None = None
    # None means every shipment: a manifest's totals are a sum, not a page.
    limit: int | None = 50
    offset: int = 0


class ShipmentsRepo:
    """Reads and writes the ``shipments`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, draft: ShipmentDraft) -> Shipment:
        shipment_id = self.session.ids.new(EntityPrefix.SHIPMENT)
        now = format_instant(self.session.clock.now())
        try:
            self.session.execute(
                """
                INSERT INTO shipments (id, reference, trader_id, mode, carrier, vessel,
                                       port_code, arrival_at, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    shipment_id,
                    draft.reference,
                    draft.trader_id,
                    draft.mode.value,
                    draft.carrier,
                    draft.vessel,
                    draft.port_code.strip().upper(),
                    format_instant(draft.arrival_at),
                    ShipmentStatus.EXPECTED.value,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            message = str(exc)
            if "shipments.reference" in message:
                raise DutyloomError(
                    ErrorCode.DUPLICATE_REFERENCE,
                    "a shipment with that reference already exists",
                    details={"reference": draft.reference},
                ) from exc
            if "FOREIGN KEY" in message:
                raise DutyloomError(
                    ErrorCode.NOT_FOUND,
                    "the trader for this shipment does not exist",
                    details={"trader_id": draft.trader_id},
                ) from exc
            raise DutyloomError(
                ErrorCode.DATABASE_CORRUPT, "shipment write rejected by the database"
            ) from exc
        self.session.record(
            "shipment",
            shipment_id,
            "create",
            {"reference": draft.reference, "mode": draft.mode.value},
        )
        return self.get(shipment_id)

    def get(self, shipment_id: str) -> Shipment:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM shipments WHERE id = ?", (shipment_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "shipment not found", details={"id": shipment_id})
        return Shipment.from_row(row)

    def find_by_reference(self, reference: str) -> Shipment | None:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM shipments WHERE reference = ?", (reference,))
        return Shipment.from_row(row) if row is not None else None

    def require_by_reference(self, reference: str) -> Shipment:
        """The shipment a caller named by reference, or the refusal every door gives.

        Eleven callers - the commands, the reports, the file and the import - each used to
        write this lookup and its refusal out again, which is eleven chances to answer an
        unknown reference differently. The refusal belongs where the lookup is.
        """
        shipment = self.find_by_reference(reference.strip())
        if shipment is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no shipment with that reference",
                details={"reference": reference},
            )
        return shipment

    def all(self, spec: ShipmentFilter) -> list[Shipment]:
        clauses: list[str] = []
        params: list[object] = []
        if spec.trader_id:
            clauses.append("trader_id = ?")
            params.append(spec.trader_id)
        if spec.status is not None:
            clauses.append("status = ?")
            params.append(spec.status.value)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        tail, tail_params = limit_tail(spec.limit, spec.offset)
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM shipments {where} ORDER BY arrival_at DESC {tail}",
            (*params, *tail_params),
        )
        return [Shipment.from_row(row) for row in rows]

    def set_arrival(self, shipment_id: str, arrival_at: datetime) -> Shipment:
        """Move the arrival instant, recording what it was."""
        current = self.get(shipment_id)
        self.session.execute(
            "UPDATE shipments SET arrival_at = ?, updated_at = ? WHERE id = ?",
            (format_instant(arrival_at), format_instant(self.session.clock.now()), shipment_id),
        )
        self.session.record(
            "shipment",
            shipment_id,
            "reschedule",
            {"from": format_instant(current.arrival_at), "to": format_instant(arrival_at)},
        )
        return self.get(shipment_id)

    def set_status(self, shipment_id: str, status: ShipmentStatus) -> Shipment:
        current = self.get(shipment_id)
        if current.status is status:
            return current
        self.session.execute(
            "UPDATE shipments SET status = ?, updated_at = ? WHERE id = ?",
            (status.value, format_instant(self.session.clock.now()), shipment_id),
        )
        self.session.record(
            "shipment",
            shipment_id,
            "transition",
            {"from": current.status.value, "to": status.value},
        )
        return self.get(shipment_id)

    def reopen(self, shipment_id: str, reason: str) -> Shipment:
        """Put a closed shipment back into the book, recording why it was reopened."""
        current = self.get(shipment_id)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            "UPDATE shipments SET status = ?, updated_at = ? WHERE id = ?",
            (ShipmentStatus.ARRIVED.value, now, shipment_id),
        )
        self.session.record(
            "shipment",
            shipment_id,
            "reopen",
            {"from": current.status.value, "to": ShipmentStatus.ARRIVED.value, "reason": reason},
        )
        return self.get(shipment_id)

    def cancel(self, shipment_id: str, reason: str) -> Shipment:
        """Record that the consignment will not arrive; the caller has decided it may."""
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            UPDATE shipments SET status = ?, cancelled_at = ?, cancel_reason = ?, updated_at = ?
             WHERE id = ?
            """,
            (ShipmentStatus.CANCELLED.value, now, reason, now, shipment_id),
        )
        self.session.record("shipment", shipment_id, "cancel", {"reason": reason})
        return self.get(shipment_id)

    def open_declaration_count(self, shipment_id: str) -> int:
        """How many declarations against this shipment are not yet released or void."""
        return self.session.count(
            """
            SELECT COUNT(*) FROM declarations
             WHERE shipment_id = ? AND state NOT IN ('released', 'void')
            """,
            (shipment_id,),
        )
