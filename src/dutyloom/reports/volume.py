"""How many declarations the desk actually handled, month by month.

Duty totals say how big the book is; volume says how busy the desk was. They move apart:
a month can carry the same money in half the files, and the month that looks quiet on
revenue is sometimes the one where twice as many declarations were lodged. This report
counts the work - created, lodged, released, voided - per month, so a broker can see
whether a slow month was a slow desk or a small one.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import month_key
from dutyloom.domain.context import Repos
from dutyloom.domain.trader_statement import charge_changes
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

DEFAULT_MONTHS = 6


@dataclass(frozen=True)
class MonthVolume:
    """One month of the desk's work."""

    month: str
    created: int
    lodged: int
    released: int
    voided: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "created": self.created,
            "lodged": self.lodged,
            "released": self.released,
            "voided": self.voided,
        }


@dataclass(frozen=True)
class TraderVolume:
    """One trader's share of the desk's work."""

    trader: str
    created: int
    lodged: int
    released: int
    voided: int

    @property
    def handled(self) -> int:
        """Files that got as far as a lodgement, which is the work that cost somebody time."""
        return self.lodged

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "created": self.created,
            "lodged": self.lodged,
            "released": self.released,
            "voided": self.voided,
        }


@dataclass(frozen=True)
class VolumeReport:
    """The months, oldest first, with the totals across them."""

    months: tuple[MonthVolume, ...]
    as_of: datetime
    traders: tuple[TraderVolume, ...] = ()

    @property
    def created(self) -> int:
        return sum(month.created for month in self.months)

    @property
    def lodged(self) -> int:
        return sum(month.lodged for month in self.months)

    @property
    def released(self) -> int:
        return sum(month.released for month in self.months)

    @property
    def voided(self) -> int:
        return sum(month.voided for month in self.months)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "months": [month.to_dict() for month in self.months],
            "created": self.created,
            "lodged": self.lodged,
            "released": self.released,
            "voided": self.voided,
            "traders": [row.to_dict() for row in self.traders],
        }


def build(
    repos: Repos,
    *,
    months: int = DEFAULT_MONTHS,
    trader_id: str | None = None,
) -> VolumeReport:
    """The last ``months`` months that have any activity, oldest first.

    Every declaration counts in the month it was created; a lodgement, release or void also
    counts in the month it happened, so one file can appear in the lodged column of one
    month and the released column of the next - which is exactly the shape a desk with a
    backlog shows. ``months`` keeps only the most recent months with any activity, and a
    value below one is treated as one rather than as "everything".
    """
    now = repos.session.clock.now()
    declarations = repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=None))
    created: dict[str, int] = {}
    lodged: dict[str, int] = {}
    released: dict[str, int] = {}
    voided: dict[str, int] = {}
    for declaration in declarations:
        born = month_key(declaration.created_at, repos.session.timezone)
        created[born] = created.get(born, 0) + 1
        if declaration.released_at is not None:
            key = month_key(declaration.released_at, repos.session.timezone)
            released[key] = released.get(key, 0) + 1
        if declaration.state is DeclarationState.VOID:
            key = month_key(declaration.updated_at, repos.session.timezone)
            voided[key] = voided.get(key, 0) + 1
    # A correction replaces declaration.lodged_at. Count the file on its first lodgement.
    for owner in {declaration.trader_id for declaration in declarations}:
        for at, kind, _, _, _ in charge_changes(repos, owner, repos.session.tomorrow()):
            if kind == "charge":
                key = month_key(at, repos.session.timezone)
                lodged[key] = lodged.get(key, 0) + 1
    labels = sorted(set(created) | set(lodged) | set(released) | set(voided))
    keep = max(1, months)
    rows = tuple(
        MonthVolume(
            month=label,
            created=created.get(label, 0),
            lodged=lodged.get(label, 0),
            released=released.get(label, 0),
            voided=voided.get(label, 0),
        )
        for label in labels[-keep:]
    )
    return VolumeReport(months=rows, as_of=now, traders=by_trader(repos, declarations))


def by_trader(repos: Repos, declarations: list[Declaration]) -> tuple[TraderVolume, ...]:
    """Fold the work per trader, the one that lodged the most files first.

    Volume says how busy the desk was; per trader it says who kept it busy, which is the number
    a fee review or a staffing decision starts from. The counts are the same ones the monthly
    rows use, so the two views cannot disagree about how many files there were.
    """
    buckets: dict[str, list[Declaration]] = {}
    for declaration in declarations:
        buckets.setdefault(declaration.trader_id, []).append(declaration)
    rows = [
        TraderVolume(
            trader=repos.traders.get(trader_id).code,
            created=len(members),
            lodged=sum(1 for member in members if member.lodged_at is not None),
            released=sum(1 for member in members if member.released_at is not None),
            voided=sum(1 for member in members if member.state is DeclarationState.VOID),
        )
        for trader_id, members in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.lodged, -row.created, row.trader)))


__all__ = [
    "DEFAULT_MONTHS",
    "MonthVolume",
    "TraderVolume",
    "VolumeReport",
    "build",
    "by_trader",
    "month_key",
]
