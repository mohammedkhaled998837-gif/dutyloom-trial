"""Duty cleared under each import licence.

A licence is what makes a restricted heading clearable at all, so the duty carried
under one is the measure of what the licence is worth to the trader - and of what
stops if the authority declines to renew it. Lines lodged without a licence
reference are kept under an empty reference so the report never silently loses
them, and only current assessments count: a superseded version is history.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money

UNLICENSED = "no licence"


@dataclass(frozen=True)
class LicenceLine:
    """One licence's contribution over the reporting window."""

    licence_ref: str
    trader_code: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    tax: Money

    @property
    def label(self) -> str:
        """What the row is called: the reference, or a name for lines with none."""
        return self.licence_ref or UNLICENSED

    def to_dict(self) -> dict[str, Any]:
        return {
            "licence": self.label,
            "trader": self.trader_code,
            "declarations": self.declarations,
            "lines": self.lines,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
        }


@dataclass(frozen=True)
class DutyByLicenceReport:
    """Every licence in the window, largest duty first."""

    since: datetime | None
    until: datetime | None
    rows: tuple[LicenceLine, ...]

    @property
    def duty_total(self) -> Money:
        running = Money.zero()
        for row in self.rows:
            running = running + row.duty
        return running

    @property
    def licences(self) -> int:
        """How many real licences carried duty, leaving out the unlicensed lines."""
        return sum(1 for row in self.rows if row.licence_ref)

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "licences": self.licences,
            "duty_total": self.duty_total.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(
    repos: Repos, *, since: datetime | None = None, until: datetime | None = None, limit: int | None = None
) -> DutyByLicenceReport:
    rows = tuple(
        LicenceLine(
            licence_ref=row.licence_ref,
            trader_code=row.trader_code,
            declarations=row.declarations,
            lines=row.lines,
            customs_value=row.customs_value,
            duty=row.duty,
            tax=row.tax,
        )
        for row in repos.assessments.licence_totals(since=since, until=until, limit=limit)
    )
    return DutyByLicenceReport(since=since, until=until, rows=rows)


__all__ = ["DutyByLicenceReport", "LicenceLine", "build"]
