"""Everything in the ledger with a date on it, in one horizon.

A broker's week is decided by dates that live in five different tables: a bond lapses, a
licence runs out, a quota closes, a bonded movement breaks, a payment plan falls due. Each of
those already has a report of its own, and each report has to be remembered and opened
separately, which is how a licence renewal gets missed on a week when the bond was the thing
on everybody's mind.

This report reads the same rows the individual reports read and puts them on one line, sorted
by how many days are left. It does not replace those reports: it answers "what is coming" so
the right one can be opened, and it says which one that is.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, tzinfo
from typing import Any

from dutyloom.clock import UTC, day_of, format_instant
from dutyloom.domain.context import Repos
from dutyloom.spec.enums import BondState, QuotaState
from dutyloom.store.quotas_repo import QuotaFilter

HORIZON_DAYS = 30

BOND = "bond"
LICENCE = "licence"
QUOTA = "quota"
TRANSIT = "transit"

OVERDUE = "overdue"
DUE_SOON = "due"
LATER = "later"


@dataclass(frozen=True)
class DeadlineLine:
    """One dated thing, and how long it has left."""

    kind: str
    reference: str
    subject: str
    due_at: datetime
    days_left: int
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "reference": self.reference,
            "subject": self.subject,
            "due_at": format_instant(self.due_at),
            "days_left": self.days_left,
            "status": self.status,
        }


@dataclass(frozen=True)
class DeadlineReport:
    """Everything due inside the horizon, soonest first."""

    as_of: datetime
    horizon_days: int
    lines: tuple[DeadlineLine, ...]

    @property
    def overdue(self) -> int:
        return sum(1 for line in self.lines if line.status == OVERDUE)

    def count_of(self, kind: str) -> int:
        return sum(1 for line in self.lines if line.kind == kind)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "horizon_days": self.horizon_days,
            "overdue": self.overdue,
            "kinds": {kind: self.count_of(kind) for kind in (BOND, LICENCE, QUOTA, TRANSIT)},
            "rows": [line.to_dict() for line in self.lines],
        }


def status_of(days_left: int, *, closing_days: int) -> str:
    """Overdue once the day has passed, due inside the window, later outside it."""
    if days_left < 0:
        return OVERDUE
    if days_left <= closing_days:
        return DUE_SOON
    return LATER


def _end_of_day(day: date) -> datetime:
    """A date-only expiry lasts until the last instant of that day.

    A licence valid to the 31st is still good on the 31st, so counting it from midnight would
    report it a day early and train the reader to ignore the warning.
    """
    return datetime.combine(day, time(23, 59, 59), tzinfo=UTC)


def build(repos: Repos, *, horizon_days: int = HORIZON_DAYS, tz: tzinfo | None = None) -> DeadlineReport:
    """Every dated obligation inside the horizon, soonest first.

    Nothing outside the horizon is listed: a report that shows everything is a report nobody
    reads. A lapsed bond or an expired licence is still listed while it is inside the horizon
    in the other direction, because the row that has already gone wrong is the one that needs
    a decision today.
    """
    now = repos.session.clock.now()
    # The deadline is a day on the desk's calendar: a facility that runs out at 23:00 in Cairo
    # is not still open because UTC has not reached midnight.
    if tz is None:
        tz = repos.session.timezone
    today = day_of(now, tz)
    lines: list[DeadlineLine] = []

    for bond in repos.billing.bonds(limit=None):
        if bond.state is BondState.CLOSED:
            continue
        # An expired facility stays on the list while it is inside the horizon the other way:
        # the row that has already gone wrong is the one that needs a decision today.
        days_left = (day_of(bond.valid_until, tz) - today).days
        if days_left > horizon_days:
            continue
        lines.append(
            DeadlineLine(
                kind=BOND,
                reference=bond.reference,
                subject=bond.kind.value,
                due_at=bond.valid_until,
                days_left=days_left,
                status=OVERDUE if bond.expired_at(now) else status_of(days_left, closing_days=horizon_days),
            )
        )

    for licence in repos.licences.all(limit=None):
        # A licence period ends on a day, so the day is what the count is against: turning it
        # into the end of that day and back again only invited a calendar in between.
        due = _end_of_day(licence.period.end)
        days_left = (licence.period.end - today).days
        if days_left > horizon_days:
            continue
        lines.append(
            DeadlineLine(
                kind=LICENCE,
                reference=licence.reference,
                subject=licence.authority,
                due_at=due,
                days_left=days_left,
                status=status_of(days_left, closing_days=horizon_days),
            )
        )

    for quota in repos.quotas.all(QuotaFilter(limit=None)):
        if quota.state is not QuotaState.OPEN:
            continue
        due = _end_of_day(quota.period.end)
        days_left = (quota.period.end - today).days
        if days_left > horizon_days:
            continue
        lines.append(
            DeadlineLine(
                kind=QUOTA,
                reference=quota.id,
                subject=quota.heading_id,
                due_at=due,
                days_left=days_left,
                status=status_of(days_left, closing_days=horizon_days),
            )
        )

    for movement in repos.billing.open_transits():
        days_left = movement.days_left(now, tz)
        if days_left > horizon_days:
            continue
        lines.append(
            DeadlineLine(
                kind=TRANSIT,
                reference=movement.id,
                subject=movement.destination,
                due_at=movement.deadline_at,
                days_left=days_left,
                status=OVERDUE if movement.is_overdue(now) else DUE_SOON,
            )
        )

    lines.sort(key=lambda line: (line.due_at, line.kind, line.reference))
    return DeadlineReport(as_of=now, horizon_days=horizon_days, lines=tuple(lines))


__all__ = [
    "BOND",
    "DUE_SOON",
    "HORIZON_DAYS",
    "LATER",
    "LICENCE",
    "OVERDUE",
    "QUOTA",
    "TRANSIT",
    "DeadlineLine",
    "DeadlineReport",
    "build",
    "status_of",
]
