"""How long goods sit between arriving and clearing.

The desk controls the paperwork, not the vessel, but it controls how long the paperwork takes - and
that is the number a client asks about after the second delay. Dwell is measured from the arrival
instant to the last release on the shipment: a consignment with four declarations is clear when the
fourth one is released, and averaging the four would report a shipment that cleared in a day as one
that took a week.

A shipment that has not cleared has no dwell time yet. It has a wait, counted to now, and it is
reported separately because a wait still running is the one somebody can shorten.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import elapsed_days, format_instant, parse_instant
from dutyloom.domain.context import Repos
from dutyloom.spec.enums import ShipmentStatus
from dutyloom.store.shipments_repo import ShipmentFilter


@dataclass(frozen=True)
class DwellRow:
    """One shipment: how long it took, or how long it has been waiting."""

    shipment: str
    trader: str
    arrival_at: datetime
    released_at: datetime | None
    days: int

    @property
    def cleared(self) -> bool:
        return self.released_at is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.shipment,
            "trader": self.trader,
            "arrival_at": format_instant(self.arrival_at),
            "released_at": format_instant(self.released_at) if self.released_at else None,
            "days": self.days,
            "cleared": self.cleared,
        }


@dataclass(frozen=True)
class DwellReport:
    """Cleared shipments first, then the ones still waiting, longest first."""

    as_of: datetime
    cleared: tuple[DwellRow, ...]
    waiting: tuple[DwellRow, ...]

    @property
    def average_cleared_days(self) -> int:
        if not self.cleared:
            return 0
        return sum(row.days for row in self.cleared) // len(self.cleared)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": format_instant(self.as_of),
            "cleared": len(self.cleared),
            "waiting": len(self.waiting),
            "average_cleared_days": self.average_cleared_days,
            "longest_wait": self.waiting[0].days if self.waiting else 0,
            "rows": [row.to_dict() for row in self.cleared + self.waiting],
        }


def build(repos: Repos, *, limit: int | None = None) -> DwellReport:
    """Dwell for the shipments that cleared, and the wait on the ones that have not."""
    now = repos.session.clock.now()
    releases = repos.declarations.last_release()
    cleared: list[DwellRow] = []
    waiting: list[DwellRow] = []
    for shipment in repos.shipments.all(ShipmentFilter(limit=limit)):
        stamp = releases.get(shipment.id)
        row = DwellRow(
            shipment=shipment.reference,
            trader=repos.traders.get(shipment.trader_id).code,
            arrival_at=shipment.arrival_at,
            released_at=parse_instant(stamp) if stamp else None,
            days=0,
        )
        if shipment.status is ShipmentStatus.EXPECTED and row.released_at is None:
            continue
        if row.released_at is not None:
            cleared.append(
                DwellRow(
                    shipment=row.shipment,
                    trader=row.trader,
                    arrival_at=row.arrival_at,
                    released_at=row.released_at,
                    days=elapsed_days(row.arrival_at, row.released_at, repos.session.timezone),
                )
            )
        else:
            waiting.append(
                DwellRow(
                    shipment=row.shipment,
                    trader=row.trader,
                    arrival_at=row.arrival_at,
                    released_at=None,
                    days=elapsed_days(row.arrival_at, now, repos.session.timezone),
                )
            )
    cleared.sort(key=lambda row: (-row.days, row.shipment))
    waiting.sort(key=lambda row: (-row.days, row.shipment))
    return DwellReport(as_of=now, cleared=tuple(cleared), waiting=tuple(waiting))


__all__ = ["DwellReport", "DwellRow", "build"]
