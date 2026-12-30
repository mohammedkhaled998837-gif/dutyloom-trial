"""The consignment book: what is arriving, what is waiting, and what has cleared.

A declaration is a tax document; a shipment is a physical thing with a carrier, a port and an
arrival date, and the two are not the same queue. This report reads the shipments themselves -
status, mode, arrival and the declarations attached to each - so a broker can see which
consignments are sitting at the port with nothing lodged against them, which is the failure
that costs demurrage rather than interest.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.spec.enums import ShipmentStatus
from dutyloom.spec.shipments import Shipment
from dutyloom.store.declarations_repo import DeclarationFilter
from dutyloom.store.shipments_repo import ShipmentFilter

STUCK_DAYS = 7


@dataclass(frozen=True)
class ShipmentLine:
    """One consignment and what is attached to it."""

    reference: str
    trader: str
    mode: str
    port: str
    arrival_at: datetime
    status: str
    days_since_arrival: int
    open_declarations: int
    stuck: bool = False

    @property
    def is_stuck(self) -> bool:
        """Arrived, still open, and past the point where somebody should have noticed."""
        return self.stuck

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "trader": self.trader,
            "mode": self.mode,
            "port": self.port,
            "arrival_at": self.arrival_at.isoformat(),
            "status": self.status,
            "days_since_arrival": self.days_since_arrival,
            "open_declarations": self.open_declarations,
            "stuck": self.stuck,
        }


@dataclass(frozen=True)
class PortLine:
    """One port and what is sitting at it."""

    port: str
    count: int
    stuck: int
    unlodged: int
    oldest_days: int
    modes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "port": self.port,
            "count": self.count,
            "stuck": self.stuck,
            "unlodged": self.unlodged,
            "oldest_days": self.oldest_days,
            "modes": list(self.modes),
        }


@dataclass(frozen=True)
class ModeLine:
    """One transport mode and what is moving on it."""

    mode: str
    count: int
    stuck: int
    unlodged: int
    oldest_days: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "count": self.count,
            "stuck": self.stuck,
            "unlodged": self.unlodged,
            "oldest_days": self.oldest_days,
        }


@dataclass(frozen=True)
class TraderShipments:
    """One trader's consignments and what is sitting at the port for them."""

    trader: str
    count: int
    stuck: int
    unlodged: int
    oldest_days: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "count": self.count,
            "stuck": self.stuck,
            "unlodged": self.unlodged,
            "oldest_days": self.oldest_days,
        }


@dataclass(frozen=True)
class ShipmentReport:
    """The consignments, the ones nobody has lodged against first."""

    lines: tuple[ShipmentLine, ...]
    as_of: datetime
    ports: tuple[PortLine, ...] = ()
    modes: tuple[ModeLine, ...] = ()
    traders: tuple[TraderShipments, ...] = ()

    @property
    def stuck(self) -> int:
        return sum(1 for line in self.lines if line.is_stuck)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "count": len(self.lines),
            "stuck": self.stuck,
            "ports": [port.to_dict() for port in self.ports],
            "modes": [mode.to_dict() for mode in self.modes],
            "traders": [trader.to_dict() for trader in self.traders],
            "rows": [line.to_dict() for line in self.lines],
        }


def is_stuck(*, status: str, days_since_arrival: int, open_declarations: int, stuck_days: int) -> bool:
    """A consignment at the port, with nothing lodged against it, past the grace period."""
    return (
        status in {ShipmentStatus.ARRIVED.value, ShipmentStatus.EXPECTED.value}
        and open_declarations == 0
        and days_since_arrival >= stuck_days
    )


def by_port(lines: tuple[ShipmentLine, ...] | list[ShipmentLine]) -> tuple[PortLine, ...]:
    """Fold the consignments into one row per port, the worst port first.

    Demurrage is charged by the day, at the port, not by the trader, so the pile that matters
    is the pile at one gate. ``unlodged`` counts consignments at that port with nothing lodged
    against them and ``stuck`` counts the ones already past the grace period: the first is the
    work to start, the second is the bill already running. The modes are carried so a port
    that only ever sees sea freight is not mistaken for one that handles everything.
    """
    buckets: dict[str, list[ShipmentLine]] = {}
    for line in lines:
        buckets.setdefault(line.port, []).append(line)
    rows = [
        PortLine(
            port=port,
            count=len(items),
            stuck=sum(1 for item in items if item.is_stuck),
            unlodged=sum(1 for item in items if item.open_declarations == 0),
            oldest_days=max(item.days_since_arrival for item in items),
            modes=tuple(sorted({item.mode for item in items})),
        )
        for port, items in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.stuck, -row.count, row.port)))


def by_mode(lines: tuple[ShipmentLine, ...] | list[ShipmentLine]) -> tuple[ModeLine, ...]:
    """Fold the consignments into one row per transport mode, the worst first.

    The mode answers a different question from the port: sea freight can sit for a fortnight
    because the vessel is late, while air freight sitting for two days is already a problem
    somebody chose not to solve. The same stuck rule is applied, so the two views never
    disagree about which consignment is late.
    """
    buckets: dict[str, list[ShipmentLine]] = {}
    for line in lines:
        buckets.setdefault(line.mode, []).append(line)
    rows = [
        ModeLine(
            mode=mode,
            count=len(items),
            stuck=sum(1 for item in items if item.is_stuck),
            unlodged=sum(1 for item in items if item.open_declarations == 0),
            oldest_days=max(item.days_since_arrival for item in items),
        )
        for mode, items in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.stuck, -row.count, row.mode)))


def by_trader(lines: tuple[ShipmentLine, ...] | list[ShipmentLine]) -> tuple[TraderShipments, ...]:
    """Fold the consignments into one row per trader, the one waiting longest first.

    The port view answers where the pile is and the mode view answers what is moving; this one
    answers whose goods they are, which is who gets the call. ``unlodged`` is the work to start
    and ``stuck`` is the bill already running, exactly as the port view counts them, so the two
    can be read side by side without one contradicting the other.
    """
    buckets: dict[str, list[ShipmentLine]] = {}
    for line in lines:
        buckets.setdefault(line.trader, []).append(line)
    rows = [
        TraderShipments(
            trader=trader,
            count=len(items),
            stuck=sum(1 for item in items if item.is_stuck),
            unlodged=sum(1 for item in items if item.open_declarations == 0),
            oldest_days=max(item.days_since_arrival for item in items),
        )
        for trader, items in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.stuck, -row.oldest_days, row.trader)))


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    status: ShipmentStatus | None = None,
    stuck_days: int = STUCK_DAYS,
) -> ShipmentReport:
    """Every consignment, the ones with nothing lodged against them first.

    An arrival date in the future reads as zero days, not a negative one: a shipment that has
    not landed yet is early, not owed days, and a negative age would sort it above the ones
    actually sitting at the port.
    """
    now = repos.session.clock.now()
    shipments = repos.shipments.all(ShipmentFilter(trader_id=trader_id, status=status, limit=None))
    lines = [_line_for(repos, shipment, now, stuck_days) for shipment in shipments]
    lines.sort(key=lambda line: (not line.is_stuck, -line.days_since_arrival, line.reference))
    ordered = tuple(lines)
    return ShipmentReport(
        lines=ordered,
        as_of=now,
        ports=by_port(ordered),
        modes=by_mode(ordered),
        traders=by_trader(ordered),
    )


def _line_for(repos: Repos, shipment: Shipment, now: datetime, stuck_days: int) -> ShipmentLine:
    open_count = repos.declarations.all(DeclarationFilter(shipment_id=shipment.id, limit=None))
    open_declarations = sum(
        1
        for declaration in open_count
        if declaration.state.value in {"draft", "lodged", "assessed", "paid", "on_hold", "amended"}
    )
    days_since_arrival = elapsed_days(shipment.arrival_at, now, repos.session.timezone)
    return ShipmentLine(
        reference=shipment.reference,
        trader=repos.traders.get(shipment.trader_id).code,
        mode=shipment.mode.value,
        port=shipment.port_code,
        arrival_at=shipment.arrival_at,
        status=shipment.status.value,
        days_since_arrival=days_since_arrival,
        open_declarations=open_declarations,
        stuck=is_stuck(
            status=shipment.status.value,
            days_since_arrival=days_since_arrival,
            open_declarations=open_declarations,
            stuck_days=stuck_days,
        ),
    )


__all__ = [
    "ModeLine",
    "PortLine",
    "ShipmentLine",
    "ShipmentReport",
    "TraderShipments",
    "build",
    "by_port",
    "by_trader",
    "is_stuck",
]
