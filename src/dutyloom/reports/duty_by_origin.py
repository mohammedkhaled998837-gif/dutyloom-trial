"""Duty and value grouped by the country the goods came from.

Origin is the one field on a line that decides whether an agreement applies at all, so a broker
reads this report before asking a client why the duty is what it is: goods from a country with a
preference program should show preferred lines, and a row with none is either a claim that was
never made or a program that does not cover that origin.

Only current assessments count. A superseded version is history, and adding it would double the
duty of every amended declaration, which is the same rule the heading and program reports keep.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money

BASIS_POINTS = 10_000


@dataclass(frozen=True)
class OriginRow:
    """One origin country's contribution over the window."""

    origin_country: str
    declarations: int
    lines: int
    preferred_lines: int
    customs_value: Money
    duty: Money
    tax: Money

    @property
    def preferred_share_bp(self) -> int:
        """Share of the lines that claimed a preference program, in basis points."""
        if self.lines == 0:
            return 0
        return self.preferred_lines * BASIS_POINTS // self.lines

    def to_dict(self) -> dict[str, Any]:
        return {
            "origin": self.origin_country,
            "declarations": self.declarations,
            "lines": self.lines,
            "preferred_lines": self.preferred_lines,
            "preferred_share": f"{self.preferred_share_bp / 100:.2f}%",
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
        }


@dataclass(frozen=True)
class DutyByOriginReport:
    """Every origin in the window, largest duty first."""

    since: datetime | None
    until: datetime | None
    rows: tuple[OriginRow, ...]

    @property
    def duty_total(self) -> Money:
        running = Money.zero()
        for row in self.rows:
            running = running + row.duty
        return running

    @property
    def preferred_total(self) -> int:
        return sum(row.preferred_lines for row in self.rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "duty_total": self.duty_total.format(symbol="$"),
            "origins": len(self.rows),
            "preferred_lines": self.preferred_total,
            "rows": [row.to_dict() for row in self.rows],
        }


def build(
    repos: Repos, *, since: datetime | None = None, until: datetime | None = None, limit: int | None = None
) -> DutyByOriginReport:
    """Duty by origin, largest first, over an optional window of lodgement."""
    rows = tuple(
        OriginRow(
            origin_country=totals.origin_country,
            declarations=totals.declarations,
            lines=totals.lines,
            preferred_lines=totals.preferred_lines,
            customs_value=totals.customs_value,
            duty=totals.duty,
            tax=totals.tax,
        )
        for totals in repos.assessments.origin_totals(since=since, until=until, limit=limit)
    )
    return DutyByOriginReport(since=since, until=until, rows=rows)


__all__ = ["DutyByOriginReport", "OriginRow", "build"]
