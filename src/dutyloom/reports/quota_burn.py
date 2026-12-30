"""Which quotas will run out before their period does.

A quota is a ceiling on a reduced rate, and the ceiling is what fails at the desk: the rate is
quoted, the goods arrive, and there is nothing left to claim. ``report quota-utilization`` says
what is left today; this report says how long it will last at the rate it is being used, which is
the question somebody asks before promising a client the rate for a shipment that arrives next
month.

The burn rate is the used quantity divided by the days the quota has been open. A quota nobody
has drawn on has no burn rate and is reported as such rather than as an infinite supply: the
projection needs evidence, and no usage is not evidence of no demand.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.quantity import Quantity
from dutyloom.spec.programs import Quota
from dutyloom.store.quotas_repo import QuotaFilter

MILLI = 1_000


@dataclass(frozen=True)
class BurnRow:
    """One quota, and how long what is left of it lasts at the current rate."""

    heading_code: str
    period_start: date
    period_end: date
    limit: Quantity
    used: Quantity
    days_open: int
    days_left: int
    per_day_milli: int

    @property
    def remaining(self) -> Quantity:
        if self.used.milli >= self.limit.milli:
            return Quantity.zero()
        return Quantity(self.limit.milli - self.used.milli)

    @property
    def exhausted(self) -> bool:
        return self.remaining.milli == 0

    @property
    def days_to_exhaustion(self) -> int | None:
        """Whole days until the rest is used up, or None when nothing is being used."""
        if self.exhausted:
            return 0
        if self.per_day_milli <= 0:
            return None
        return self.remaining.milli // self.per_day_milli

    @property
    def outlasts_the_period(self) -> bool:
        """True when what is left covers the days the quota has left."""
        to_exhaustion = self.days_to_exhaustion
        if to_exhaustion is None:
            return True
        return to_exhaustion >= self.days_left

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading_code,
            "period_start": self.period_start.isoformat(),
            "period_end": self.period_end.isoformat(),
            "limit": f"{self.limit.milli / MILLI:.3f}",
            "used": f"{self.used.milli / MILLI:.3f}",
            "remaining": f"{self.remaining.milli / MILLI:.3f}",
            "days_open": self.days_open,
            "days_left": self.days_left,
            "per_day": f"{self.per_day_milli / MILLI:.3f}",
            "days_to_exhaustion": self.days_to_exhaustion,
            "exhausted": self.exhausted,
            "outlasts_the_period": self.outlasts_the_period,
        }


@dataclass(frozen=True)
class QuotaBurnReport:
    """Every quota, the ones about to run dry first."""

    as_of: date
    rows: tuple[BurnRow, ...]

    @property
    def short(self) -> tuple[BurnRow, ...]:
        """The quotas that will run out before their period ends."""
        return tuple(row for row in self.rows if not row.exhausted and not row.outlasts_the_period)

    @property
    def exhausted(self) -> tuple[BurnRow, ...]:
        return tuple(row for row in self.rows if row.exhausted)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "quotas": len(self.rows),
            "short": len(self.short),
            "exhausted": len(self.exhausted),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, limit: int | None = None, short_only: bool = False) -> QuotaBurnReport:
    """Every quota with its burn rate, the ones that will not last the period first."""
    today = repos.today()
    quotas = repos.quotas.all(QuotaFilter(limit=limit))
    heading_ids = [quota.heading_id for quota in quotas]
    headings = repos.tariff.require_many(heading_ids) if heading_ids else {}
    rows = [_row_for(quota, today, headings) for quota in quotas]
    if short_only:
        rows = [row for row in rows if not row.exhausted and not row.outlasts_the_period]
    rows.sort(key=_sort_key)
    return QuotaBurnReport(as_of=today, rows=tuple(rows))


def _row_for(quota: Quota, today: date, headings: dict[str, Any]) -> BurnRow:
    days_open = max(1, (min(today, quota.period.end) - quota.period.start).days + 1)
    days_left = max(0, (quota.period.end - today).days)
    heading = headings.get(quota.heading_id)
    return BurnRow(
        heading_code=getattr(heading, "code", ""),
        period_start=quota.period.start,
        period_end=quota.period.end,
        limit=quota.limit_quantity,
        used=quota.used_quantity,
        days_open=days_open,
        days_left=days_left,
        per_day_milli=quota.used_quantity.milli // days_open,
    )


def _sort_key(row: BurnRow) -> tuple[int, int, str]:
    """Exhausted last, then the shortest run-out first, then the heading code."""
    if row.exhausted:
        return (2, 0, row.heading_code)
    to_exhaustion = row.days_to_exhaustion
    return (0 if not row.outlasts_the_period else 1, to_exhaustion or 0, row.heading_code)


__all__ = ["BurnRow", "QuotaBurnReport", "build"]
