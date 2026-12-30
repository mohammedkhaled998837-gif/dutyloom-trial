"""Bonded movements and the deadlines they carry.

Goods moved under bond leave the port without duty paid, against a promise to close the
movement at the destination inside a fixed number of days. A movement that runs past its
deadline turns into a debt the bond answers for, and it does so silently: nothing in the
declaration changes when the clock runs out. This report lists every open movement with the
days it has left, so the ones about to break are visible while there is still time to close
them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos

CLOSING_DAYS = 7

OPEN = "open"
OVERDUE = "overdue"
CLOSING = "closing"


@dataclass(frozen=True)
class TransitLine:
    """One open movement and how long it has left."""

    transit: str
    declaration: str
    bond: str
    destination: str
    deadline_at: datetime
    days_left: int
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "transit": self.transit,
            "declaration": self.declaration,
            "bond": self.bond,
            "destination": self.destination,
            "deadline_at": self.deadline_at.isoformat(),
            "days_left": self.days_left,
            "status": self.status,
        }


@dataclass(frozen=True)
class TransitReport:
    """The open movements, the ones already late first."""

    lines: tuple[TransitLine, ...]
    as_of: datetime

    @property
    def overdue(self) -> int:
        return sum(1 for line in self.lines if line.status == OVERDUE)

    @property
    def closing(self) -> int:
        return sum(1 for line in self.lines if line.status == CLOSING)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "open": len(self.lines),
            "overdue": self.overdue,
            "closing": self.closing,
            "rows": [line.to_dict() for line in self.lines],
        }


def status_of(days_left: int, *, closing_days: int = CLOSING_DAYS) -> str:
    """Overdue once the deadline has passed, closing inside the warning window."""
    if days_left < 0:
        return OVERDUE
    if days_left <= closing_days:
        return CLOSING
    return OPEN


def build(repos: Repos, *, closing_days: int = CLOSING_DAYS) -> TransitReport:
    """Every open bonded movement, the one closest to breaking first.

    Only open movements appear: a closed one has been discharged and an expired one is a debt
    now, not a journey. Days left count calendar dates in the desk zone. A deadline today
    reads zero both before and after it passes. The instant decides when it becomes overdue.
    """
    now = repos.session.clock.now()
    lines: list[TransitLine] = []
    for movement in repos.billing.open_transits():
        declaration = repos.declarations.get(movement.declaration_id)
        bond = repos.billing.get_bond(movement.bond_id)
        days_left = movement.days_left(now, repos.session.timezone)
        lines.append(
            TransitLine(
                transit=movement.id,
                declaration=declaration.number,
                bond=bond.reference,
                destination=movement.destination,
                deadline_at=movement.deadline_at,
                days_left=days_left,
                status=OVERDUE
                if movement.is_overdue(now)
                else status_of(days_left, closing_days=closing_days),
            )
        )
    lines.sort(key=lambda line: (line.deadline_at, line.transit))
    return TransitReport(lines=tuple(lines), as_of=now)


__all__ = ["CLOSING", "OPEN", "OVERDUE", "TransitLine", "TransitReport", "build", "status_of"]
