"""Licences by how long they have left, because an expired one stops the goods.

A restricted heading cannot be declared without a licence that covers the day of
lodgement, and the failure is discovered at the desk, with the container already at the
gate. This report reads every licence the broker holds, works out the days remaining
against the clock, and puts the ones about to lapse first - an expiry warning that arrives
with a month to spare is a renewal, one that arrives afterwards is an apology.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.spec.licences import Licence

EXPIRING_DAYS = 30

EXPIRED = "expired"
EXPIRING = "expiring"
ACTIVE = "active"


@dataclass(frozen=True)
class LicenceLine:
    """One licence and how long it has left."""

    reference: str
    authority: str
    trader: str
    heading: str
    valid_from: date
    valid_to: date
    days_left: int
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "authority": self.authority,
            "trader": self.trader,
            "heading": self.heading,
            "valid_from": self.valid_from.isoformat(),
            "valid_to": self.valid_to.isoformat(),
            "days_left": self.days_left,
            "status": self.status,
        }


@dataclass(frozen=True)
class LicenceReport:
    """The licences, soonest expiry first, with the counts that matter."""

    lines: tuple[LicenceLine, ...]
    as_of: datetime

    def _count(self, status: str) -> int:
        return sum(1 for line in self.lines if line.status == status)

    @property
    def expired(self) -> int:
        return self._count(EXPIRED)

    @property
    def expiring(self) -> int:
        return self._count(EXPIRING)

    @property
    def active(self) -> int:
        return self._count(ACTIVE)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "count": len(self.lines),
            "expired": self.expired,
            "expiring": self.expiring,
            "active": self.active,
            "licences": [line.to_dict() for line in self.lines],
        }


def status_of(days_left: int, *, expiring_days: int = EXPIRING_DAYS) -> str:
    """Expired once the last covered day has passed, expiring inside the warning window."""
    if days_left < 0:
        return EXPIRED
    if days_left <= expiring_days:
        return EXPIRING
    return ACTIVE


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    expiring_days: int = EXPIRING_DAYS,
) -> LicenceReport:
    """Every licence, soonest expiry first.

    The days are counted against the clock's own day, so a licence whose last covered day
    is today still reads as expiring rather than expired: the goods can still be lodged
    today, and a report that says otherwise would send somebody to the phone for nothing.
    """
    today = repos.today()
    licences = repos.licences.all(trader_id, limit=None)
    lines: list[LicenceLine] = []
    for licence in licences:
        days_left = (licence.period.end - today).days
        lines.append(_line_for(repos, licence, days_left, expiring_days))
    lines.sort(key=lambda line: (line.days_left, line.reference))
    return LicenceReport(lines=tuple(lines), as_of=repos.session.clock.now())


def _line_for(repos: Repos, licence: Licence, days_left: int, expiring_days: int) -> LicenceLine:
    trader = repos.traders.get(licence.trader_id)
    heading = repos.tariff.get(licence.heading_id)
    return LicenceLine(
        reference=licence.reference,
        authority=licence.authority,
        trader=trader.code,
        heading=heading.code,
        valid_from=licence.period.start,
        valid_to=licence.period.end,
        days_left=days_left,
        status=status_of(days_left, expiring_days=expiring_days),
    )
