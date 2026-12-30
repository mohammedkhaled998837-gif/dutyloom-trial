"""Whether this trader can lodge anything today.

Three separate things decide that, and they live in three tables: a bond has to be
active and under its limit, a licence has to cover the heading on the day, and a
quota has to have quantity left. A broker discovers a missing one at the counter,
which is the worst possible moment.

The report states each of the three plainly and then answers the one question that
matters: is there headroom on a facility that is usable right now.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.enums import QuotaState
from dutyloom.store.quotas_repo import QuotaFilter


@dataclass(frozen=True)
class BondLine:
    """One deferred-duty facility and what is left on it."""

    reference: str
    kind: str
    available: Money
    valid_until: date
    usable: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "kind": self.kind,
            "available": self.available.format(symbol="$"),
            "valid_until": self.valid_until.isoformat(),
            "usable": self.usable,
        }


@dataclass(frozen=True)
class QuotaLine:
    """One quota and what is left in it."""

    heading: str
    remaining: str
    ends_on: date
    open_now: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading,
            "remaining": self.remaining,
            "ends_on": self.ends_on.isoformat(),
            "open_now": self.open_now,
        }


@dataclass(frozen=True)
class LicenceLine:
    """One licence and how long it has left."""

    reference: str
    authority: str
    ends_on: date
    days_left: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "authority": self.authority,
            "ends_on": self.ends_on.isoformat(),
            "days_left": self.days_left,
        }


@dataclass(frozen=True)
class Capacity:
    """The three facilities, and the verdict that follows from them."""

    as_of: date
    trader: str | None
    bonds: tuple[BondLine, ...]
    quotas: tuple[QuotaLine, ...]
    licences: tuple[LicenceLine, ...]

    @property
    def headroom(self) -> Money:
        return Money(sum(line.available.cents for line in self.bonds if line.usable))

    @property
    def lodge_ready(self) -> bool:
        return self.headroom.cents > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "trader": self.trader or "",
            "bond_headroom": self.headroom.format(symbol="$"),
            "lodge_ready": self.lodge_ready,
            "open_quotas": sum(1 for line in self.quotas if line.open_now),
            "bonds": [line.to_dict() for line in self.bonds],
            "quotas": [line.to_dict() for line in self.quotas],
            "licences": [line.to_dict() for line in self.licences],
        }


def build(
    repos: Repos,
    *,
    now: datetime | None = None,
    trader_id: str | None = None,
    trader_code: str | None = None,
) -> Capacity:
    """Read the three facilities as of one instant."""
    moment = now or repos.session.clock.now()
    tz = repos.session.timezone
    today = day_of(moment, tz)
    bonds = tuple(
        BondLine(
            reference=bond.reference,
            kind=bond.kind.value,
            available=bond.available(),
            valid_until=day_of(bond.valid_until, tz),
            usable=bond.is_usable_at(moment),
        )
        for bond in repos.billing.bonds(trader_id, limit=None)
    )
    quotas = tuple(
        QuotaLine(
            heading=quota.heading_id,
            remaining=quota.remaining().format(),
            ends_on=quota.period.end,
            open_now=quota.is_open_on(today) and quota.remaining().milli > 0,
        )
        for quota in repos.quotas.all(
            QuotaFilter(state=QuotaState.OPEN, on_day=today, limit=None, trader_id=trader_id)
        )
    )
    licences = tuple(
        LicenceLine(
            reference=licence.reference,
            authority=licence.authority,
            ends_on=licence.period.end,
            days_left=(licence.period.end - today).days,
        )
        for licence in repos.licences.all(trader_id, limit=None)
        if licence.period.end >= today
    )
    return Capacity(
        as_of=today,
        trader=trader_code,
        bonds=bonds,
        quotas=quotas,
        licences=licences,
    )
