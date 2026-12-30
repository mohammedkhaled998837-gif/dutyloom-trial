"""The bond book: what each facility covers, what is left, and when it lapses.

A bond is a promise to the authority that the duty will be paid, so a bond that has lapsed is
not a paperwork problem - it is a declaration that can no longer be lodged. The capacity
report answers "can this trader lodge today"; this one answers "which facility is about to
stop answering", across every trader at once, with the drawn and available amounts beside the
expiry so a renewal can be started before the gate closes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, day_of
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.billing import Bond
from dutyloom.spec.enums import BondState

EXPIRING_DAYS = 30

ACTIVE = "active"
EXPIRING = "expiring"
EXPIRED = "expired"
CLOSED = "closed"


@dataclass(frozen=True)
class BondLine:
    """One facility and how long it has left."""

    reference: str
    trader: str
    kind: str
    limit: Money
    used: Money
    valid_until: datetime
    days_left: int
    status: str

    @property
    def available(self) -> Money:
        return Money(max(0, self.limit.cents - self.used.cents))

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "trader": self.trader,
            "kind": self.kind,
            "limit": self.limit.format(symbol="$"),
            "used": self.used.format(symbol="$"),
            "available": self.available.format(symbol="$"),
            "valid_until": self.valid_until.isoformat(),
            "days_left": self.days_left,
            "status": self.status,
        }


@dataclass(frozen=True)
class BondReport:
    """The book, soonest expiry first, with the totals a renewal needs."""

    lines: tuple[BondLine, ...]
    as_of: datetime

    @property
    def expiring(self) -> int:
        return sum(1 for line in self.lines if line.status == EXPIRING)

    @property
    def available(self) -> Money:
        return Money(sum(line.available.cents for line in self.lines if line.status != CLOSED))

    @property
    def used(self) -> Money:
        return Money(sum(line.used.cents for line in self.lines if line.status != CLOSED))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "count": len(self.lines),
            "expiring": self.expiring,
            "used": self.used.format(symbol="$"),
            "available": self.available.format(symbol="$"),
            "rows": [line.to_dict() for line in self.lines],
        }


def status_of(
    bond: Bond,
    today: date | datetime,
    *,
    expiring_days: int = EXPIRING_DAYS,
    tz: tzinfo = UTC,
) -> str:
    """Closed beats expired beats expiring: a closed facility has no deadline left to miss.

    The expiry is a stored UTC instant, and the day it lands on is the desk's day: a facility
    that runs out at 23:00 in Cairo is not still open because UTC has not reached midnight.
    """
    if bond.state is BondState.CLOSED:
        return CLOSED
    expires = day_of(bond.valid_until, tz)
    if isinstance(today, datetime):
        if bond.expired_at(today):
            return EXPIRED
        today = day_of(today, tz)
    elif bond.expired_on(today, tz):
        return EXPIRED
    if (expires - today).days <= expiring_days:
        return EXPIRING
    return ACTIVE


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    expiring_days: int = EXPIRING_DAYS,
) -> BondReport:
    """Every bond, soonest expiry first.

    A closed bond is listed last rather than dropped: it is the record of a facility that once
    carried duty, and an auditor asking why a trader stopped lodging needs to see it closed
    rather than absent.
    """
    now = repos.session.clock.now()
    today = repos.today()
    tz = repos.session.timezone
    lines: list[BondLine] = []
    for bond in repos.billing.bonds(trader_id, limit=None):
        lines.append(
            BondLine(
                reference=bond.reference,
                trader=repos.traders.get(bond.trader_id).code,
                kind=bond.kind.value,
                limit=bond.limit,
                used=bond.used,
                valid_until=bond.valid_until,
                days_left=(day_of(bond.valid_until, tz) - today).days,
                status=status_of(bond, now, expiring_days=expiring_days, tz=tz),
            )
        )
    lines.sort(key=lambda line: (line.status == CLOSED, line.days_left, line.reference))
    return BondReport(lines=tuple(lines), as_of=now)
