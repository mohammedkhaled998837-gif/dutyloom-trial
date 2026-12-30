"""Bonded transit movements: the journeys a bond backs.

Split out of :mod:`dutyloom.store.bond_repo` when that module passed the size a reviewer
can hold. The two are neighbours rather than one thing: a bond is room that a charge uses
until it is settled, and a transit movement is a journey that has to be closed before its
deadline or it is reported as expired. The methods are mixed into
:class:`dutyloom.store.billing_repo.BillingRepo` as ``TransitBook``, so callers still reach
them as ``repos.billing``.
"""

from __future__ import annotations

from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.spec.billing import TransitMovement
from dutyloom.spec.enums import TransitState
from dutyloom.store.db import Session

_TRANSIT_COLUMNS = (
    "id, declaration_id, bond_id, destination, deadline_at, state, closed_at, created_at, updated_at"
)


class TransitBook:
    """The bonded-movement side of the billing repository."""

    session: Session

    def open_transit(
        self, declaration_id: str, bond_id: str, destination: str, deadline_at: datetime
    ) -> TransitMovement:
        transit_id = self.session.ids.new(EntityPrefix.TRANSIT)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            INSERT INTO transit_movements (id, declaration_id, bond_id, destination, deadline_at,
                                           state, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                transit_id,
                declaration_id,
                bond_id,
                destination.strip().upper(),
                format_instant(deadline_at),
                TransitState.OPEN.value,
                now,
                now,
            ),
        )
        self.session.record(
            "transit_movement",
            transit_id,
            "create",
            {"declaration_id": declaration_id, "destination": destination.upper()},
        )
        return self.get_transit(transit_id)

    def get_transit(self, transit_id: str) -> TransitMovement:
        row = self.session.query_one(
            f"SELECT {_TRANSIT_COLUMNS} FROM transit_movements WHERE id = ?", (transit_id,)
        )
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "transit movement not found", details={"id": transit_id})
        return TransitMovement.from_row(row)

    def open_transits_for(self, declaration_id: str) -> list[TransitMovement]:
        """Movements this declaration still has open."""
        rows = self.session.query(
            f"SELECT {_TRANSIT_COLUMNS} FROM transit_movements "
            "WHERE declaration_id = ? AND closed_at IS NULL ORDER BY deadline_at",
            (declaration_id,),
        )
        return [TransitMovement.from_row(row) for row in rows]

    def open_transits(self) -> list[TransitMovement]:
        rows = self.session.query(
            f"SELECT {_TRANSIT_COLUMNS} FROM transit_movements WHERE closed_at IS NULL ORDER BY deadline_at",
        )
        return [TransitMovement.from_row(row) for row in rows]

    def open_transits_for_bond(self, bond_id: str) -> list[TransitMovement]:
        """Bonded movements still open under one facility, earliest deadline first."""
        rows = self.session.query(
            f"SELECT {_TRANSIT_COLUMNS} FROM transit_movements WHERE closed_at IS NULL AND bond_id = ? "
            "ORDER BY deadline_at",
            (bond_id,),
        )
        return [TransitMovement.from_row(row) for row in rows]

    def set_transit_deadline(self, transit_id: str, deadline_at: datetime, *, reason: str) -> TransitMovement:
        """Move a movement's deadline, recording what it was."""
        current = self.get_transit(transit_id)
        if current.is_overdue(self.session.clock.now()):
            raise DutyloomError(
                ErrorCode.CONFLICT, "deadline passed, record the arrival with bond transit-close --arrived-at"
            )
        self.session.execute(
            "UPDATE transit_movements SET deadline_at = ?, updated_at = ? WHERE id = ?",
            (format_instant(deadline_at), format_instant(self.session.clock.now()), transit_id),
        )
        self.session.record(
            "transit_movement",
            transit_id,
            "extend",
            {
                "from": format_instant(current.deadline_at),
                "to": format_instant(deadline_at),
                "reason": reason,
            },
        )
        return self.get_transit(transit_id)

    def close_transit(
        self, transit_id: str, closed_at: datetime, *, explicit: bool = False
    ) -> TransitMovement:
        """Keep both instants so a confirmed arrival cannot erase lateness."""
        current = self.get_transit(transit_id)
        self.session.require_occurred(closed_at)
        if current.state is TransitState.CLOSED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this movement is already closed",
                details={"transit": current.id},
            )
        if closed_at < current.created_at:
            raise DutyloomError(ErrorCode.INVALID_DATE, "arrival predates the movement")
        if current.is_overdue(self.session.clock.now()) and not explicit:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "movement overdue, record the actual arrival with bond transit-close --arrived-at",
                details={"transit": current.id, "deadline": format_instant(current.deadline_at)},
            )
        self.session.execute(
            "UPDATE transit_movements SET state = ?, closed_at = ?, updated_at = ? WHERE id = ?",
            (
                TransitState.CLOSED.value,
                format_instant(closed_at),
                format_instant(self.session.clock.now()),
                transit_id,
            ),
        )
        self.session.record(
            "transit_movement",
            transit_id,
            "transition",
            {
                "from": current.state.value,
                "to": "closed",
                "arrived_at": format_instant(closed_at),
                "deadline": format_instant(current.deadline_at),
                "late": closed_at > current.deadline_at,
            },
        )
        return self.get_transit(transit_id)

    def expire_transits(self, now: datetime) -> list[TransitMovement]:
        rows = self.session.query(
            f"SELECT {_TRANSIT_COLUMNS} FROM transit_movements WHERE state = ? AND deadline_at < ?",
            (TransitState.OPEN.value, format_instant(now)),
        )
        expired: list[TransitMovement] = []
        for row in rows:
            movement = TransitMovement.from_row(row)
            self.session.execute(
                "UPDATE transit_movements SET state = ?, updated_at = ? WHERE id = ?",
                (TransitState.EXPIRED.value, format_instant(now), movement.id),
            )
            self.session.record(
                "transit_movement",
                movement.id,
                "transition",
                {"from": movement.state.value, "to": "expired"},
            )
            expired.append(self.get_transit(movement.id))
        return expired
