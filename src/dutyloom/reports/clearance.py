"""How long a declaration takes to clear, and which months were slow.

Clearance is the number the trader actually feels: the days between lodging and release,
when the goods are sitting and the money is already committed. A broker who cannot say
what its own median is cannot promise anything to the next customer, and a month that
drifts upward is the first sign a desk has taken on more than it can process.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, day_of, elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

SLOWEST_LIMIT = 10

#: The row a clearance lands in when nothing on it names a port.
UNKNOWN_PORT = "unknown"


@dataclass(frozen=True)
class ClearanceLine:
    """One declaration that was lodged and then released."""

    declaration: str
    trader: str
    lodged_at: datetime
    released_at: datetime
    days: int
    port: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "port": self.port,
            "lodged_at": self.lodged_at.isoformat(),
            "released_at": self.released_at.isoformat(),
            "days": self.days,
        }


@dataclass(frozen=True)
class MonthBucket:
    """One month of lodgements and how quickly they cleared."""

    month: str
    count: int
    median_days: int
    mean_days: float
    slowest_days: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "count": self.count,
            "median_days": self.median_days,
            "mean_days": round(self.mean_days, 2),
            "slowest_days": self.slowest_days,
        }


@dataclass(frozen=True)
class PortBucket:
    """One port and how quickly the files lodged there cleared."""

    port: str
    count: int
    median_days: int
    mean_days: float
    slowest_days: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "port": self.port,
            "count": self.count,
            "median_days": self.median_days,
            "mean_days": round(self.mean_days, 2),
            "slowest_days": self.slowest_days,
        }


@dataclass(frozen=True)
class ClearanceReport:
    """The slowest clearances plus the monthly shape behind them."""

    lines: tuple[ClearanceLine, ...]
    months: tuple[MonthBucket, ...]
    ports: tuple[PortBucket, ...] = ()

    @property
    def count(self) -> int:
        return len(self.lines)

    @property
    def median_days(self) -> int:
        return median_of([line.days for line in self.lines])

    @property
    def mean_days(self) -> float:
        if not self.lines:
            return 0.0
        return sum(line.days for line in self.lines) / len(self.lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "count": self.count,
            "median_days": self.median_days,
            "mean_days": round(self.mean_days, 2),
            "slowest": [line.to_dict() for line in self.lines],
            "months": [bucket.to_dict() for bucket in self.months],
            "ports": [bucket.to_dict() for bucket in self.ports],
        }


def median_of(values: list[int]) -> int:
    """The middle value, rounded down for an even count so the answer stays whole days."""
    if not values:
        return 0
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) // 2


def month_key(instant: datetime, tz: tzinfo = UTC) -> str:
    """The lodgement month on the desk calendar."""
    day = day_of(instant, tz)
    return f"{day.year:04d}-{day.month:02d}"


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    slowest: int = SLOWEST_LIMIT,
) -> ClearanceReport:
    """Every released declaration with a real lodgement date, longest clearance first.

    A declaration released without a recorded lodgement cannot be timed, so it is left
    out rather than counted as zero days - a zero would drag the median down and hide
    the slow files behind a data gap.
    """
    slowest = max(slowest, 1)
    declarations = repos.declarations.all(
        DeclarationFilter(state=DeclarationState.RELEASED, trader_id=trader_id, limit=None)
    )
    lines: list[ClearanceLine] = []
    for declaration in declarations:
        if declaration.lodged_at is None or declaration.released_at is None:
            continue
        days = elapsed_days(declaration.lodged_at, declaration.released_at, repos.session.timezone)
        trader = repos.traders.get(declaration.trader_id)
        lines.append(
            ClearanceLine(
                declaration=declaration.number,
                trader=trader.code,
                lodged_at=declaration.lodged_at,
                released_at=declaration.released_at,
                days=days,
                port=port_of(repos, declaration),
            )
        )
    months: dict[str, list[int]] = {}
    for line in lines:
        months.setdefault(month_key(line.lodged_at, repos.session.timezone), []).append(line.days)
    buckets = tuple(
        MonthBucket(
            month=month,
            count=len(days),
            median_days=median_of(days),
            mean_days=sum(days) / len(days),
            slowest_days=max(days),
        )
        for month, days in sorted(months.items())
    )
    lines.sort(key=lambda line: (-line.days, line.declaration))
    return ClearanceReport(lines=tuple(lines[:slowest]), months=buckets, ports=by_port(lines))


def port_of(repos: Repos, declaration: Declaration) -> str | None:
    """The port a declaration cleared through, when it came in on a shipment.

    Every declaration carries the shipment it was lodged against, and the shipment carries the
    port, so the port is read rather than guessed from the trader.
    """
    return repos.shipments.get(declaration.shipment_id).port_code


def by_port(lines: tuple[ClearanceLine, ...] | list[ClearanceLine]) -> tuple[PortBucket, ...]:
    """Fold the clearances per port, the slowest median first.

    Demurrage is charged by the day at one gate, so the port that clears slowly is the one that
    costs money whatever the book-wide median says. A declaration with no port keeps its own
    row under ``unknown`` instead of being dropped: a file that cannot be placed is itself worth
    a look.
    """
    buckets: dict[str, list[int]] = {}
    for line in lines:
        buckets.setdefault(line.port or UNKNOWN_PORT, []).append(line.days)
    rows = [
        PortBucket(
            port=port,
            count=len(days),
            median_days=median_of(days),
            mean_days=sum(days) / len(days),
            slowest_days=max(days),
        )
        for port, days in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.median_days, -row.count, row.port)))


__all__ = [
    "SLOWEST_LIMIT",
    "UNKNOWN_PORT",
    "ClearanceLine",
    "ClearanceReport",
    "MonthBucket",
    "PortBucket",
    "build",
    "by_port",
    "median_of",
    "month_key",
    "port_of",
]
