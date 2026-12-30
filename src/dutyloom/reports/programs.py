"""What the preference programs actually saved, program by program.

A program is a promise that goods from a named origin pay less, or nothing, against a
certificate. One failure hides inside that promise and never shows up in a duty
total: a program that nobody claimed because the broker forgot it existed, while the goods
paid full duty.

So the register is the list, not the claims. Each program that was claimed gets its lines,
its value, the duty that came with them, the rate that implies, and the day it was last
claimed. A program nobody claimed still appears, at zero and undated, which is exactly the
row worth reading.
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
class ProgramLine:
    """One program's share of the window."""

    code: str
    name: str
    agreement: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    last_claimed_at: datetime | None

    @property
    def effective_rate_bp(self) -> int:
        """Duty as basis points of the value these lines carried.

        A program that removes duty outright lands at zero here, which is the number a
        client asks about: what did the certificate actually buy.
        """
        if self.customs_value.is_zero():
            return 0
        return self.duty.cents * BASIS_POINTS // self.customs_value.cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "agreement": self.agreement,
            "declarations": self.declarations,
            "lines": self.lines,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "effective_rate_bp": self.effective_rate_bp,
            "last_claimed_at": format_instant(self.last_claimed_at) if self.last_claimed_at else None,
        }


@dataclass(frozen=True)
class ProgramsReport:
    """Every program in the register, with what it carried in the window."""

    since: datetime | None
    until: datetime | None
    rows: tuple[ProgramLine, ...]

    @property
    def duty_total(self) -> Money:
        running = Money.zero()
        for row in self.rows:
            running = running + row.duty
        return running

    @property
    def idle_count(self) -> int:
        """Programs in the register that carried nothing in the window."""
        return sum(1 for row in self.rows if not row.lines)

    @property
    def claimed_count(self) -> int:
        return sum(1 for row in self.rows if row.lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "duty_total": self.duty_total.format(symbol="$"),
            "idle_programs": self.idle_count,
            "claimed_programs": self.claimed_count,
            "rows": [row.to_dict() for row in self.rows],
        }


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int | None = None,
) -> ProgramsReport:
    """Every program, the ones carrying the most duty first."""
    rows = tuple(
        ProgramLine(
            code=row.code,
            name=row.name,
            agreement=row.agreement,
            declarations=row.declarations,
            lines=row.lines,
            customs_value=row.customs_value,
            duty=row.duty,
            last_claimed_at=row.last_claimed_at,
        )
        for row in repos.assessments.program_totals(since=since, until=until, limit=limit)
    )
    return ProgramsReport(since=since, until=until, rows=rows)
