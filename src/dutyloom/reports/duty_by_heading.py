"""Duty and value grouped by tariff heading.

For a period, take each change at its own heading and on its own date.
An all-time snapshot needs only the charge that stood at its close.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.domain.trader_statement import charge_changes
from dutyloom.money import Money


@dataclass(frozen=True)
class HeadingTotal:
    """One heading's contribution over the reporting window."""

    heading_code: str
    description: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    tax: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading_code,
            "description": self.description,
            "declarations": self.declarations,
            "lines": self.lines,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
        }


@dataclass(frozen=True)
class DutyByHeadingReport:
    """Every heading in the window, largest duty first."""

    since: datetime | None
    until: datetime | None
    rows: tuple[HeadingTotal, ...]

    @property
    def duty_total(self) -> Money:
        running = Money.zero()
        for row in self.rows:
            running = running + row.duty
        return running

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "duty_total": self.duty_total.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(
    repos: Repos, *, since: datetime | None = None, until: datetime | None = None, limit: int | None = None
) -> DutyByHeadingReport:
    if since is not None:
        rows = _changes(repos, since, until or repos.session.tomorrow())
        return DutyByHeadingReport(since, until, tuple(rows[:limit] if limit is None or limit >= 0 else rows))
    totals = tuple(
        HeadingTotal(
            heading_code=row.heading_code,
            description=row.description,
            declarations=row.declarations,
            lines=row.lines,
            customs_value=row.customs_value,
            duty=row.duty,
            tax=row.tax,
        )
        for row in repos.assessments.heading_totals(since=since, until=until, limit=limit)
    )
    return DutyByHeadingReport(since=since, until=until, rows=totals)


def _changes(repos: Repos, since: datetime, until: datetime) -> list[HeadingTotal]:
    """Count first lodgements. Money follows both sides of every change of heading."""
    declarations: dict[str, set[str]] = {}
    lines: dict[str, int] = {}
    amounts: dict[str, list[int]] = {}
    for trader in repos.traders.every():
        for at, kind, _, old, new in charge_changes(repos, trader.id, until):
            if at < since:
                continue
            for version, sign in ((old, -1), (new, 1)):
                if version is None:
                    continue
                for line in repos.assessments.lines(version.id):
                    code = line.heading_code
                    if kind == "charge":
                        declarations.setdefault(code, set()).add(version.declaration_id)
                        lines[code] = lines.get(code, 0) + 1
                    totals = amounts.setdefault(code, [0, 0, 0])
                    for i, value in enumerate((line.customs_value, line.duty, line.tax)):
                        totals[i] += sign * value.cents
    rows = []
    for code, (value, duty, tax) in amounts.items():
        heading = repos.tariff.find_by_code(code)
        rows.append(
            HeadingTotal(
                code,
                heading.description if heading else "",
                len(declarations.get(code, set())),
                lines.get(code, 0),
                Money(value),
                Money(duty),
                Money(tax),
            )
        )
    return sorted(rows, key=lambda row: (-row.duty.cents, row.heading_code))
