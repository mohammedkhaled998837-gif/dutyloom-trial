"""Whether an assessment still rests on the data it was computed from.

A declaration is assessed once and released days or weeks later. In between, the
schedule can change: a rate is corrected, a heading is withdrawn, a preference
program lapses. The duty already charged stays as it was - it was correct when it
was computed - but a broker about to release goods needs to know that the figures
no longer follow from today's data.

This report compares the rules recorded on the assessment lines with the rules the
schedule holds now. It recomputes nothing and charges nothing: it says which lines
drifted and how, so a person decides whether to amend.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money


class DriftKind(str, Enum):
    """How one assessed line stopped matching the schedule."""

    UNCHANGED = "unchanged"
    RATE_CHANGED = "rate_changed"
    BASIS_CHANGED = "basis_changed"
    HEADING_WITHDRAWN = "heading_withdrawn"


@dataclass(frozen=True)
class DriftRow:
    """One assessed line and what the schedule says about it today."""

    declaration: str
    line_no: int
    heading: str
    kind: DriftKind
    stored_basis: str
    stored_rate_bp: int
    current_basis: str
    current_rate_bp: int
    stored_duty: Money

    @property
    def drifted(self) -> bool:
        return self.kind is not DriftKind.UNCHANGED

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "line": self.line_no,
            "heading": self.heading,
            "kind": self.kind.value,
            "drifted": self.drifted,
            "stored_basis": self.stored_basis,
            "stored_rate_bp": self.stored_rate_bp,
            "current_basis": self.current_basis,
            "current_rate_bp": self.current_rate_bp,
            "stored_duty": self.stored_duty.format(symbol="$"),
        }


@dataclass(frozen=True)
class DriftReport:
    """Every line of one assessment, and whether it still holds."""

    declaration: str
    state: str
    rows: tuple[DriftRow, ...]

    @property
    def drifted(self) -> tuple[DriftRow, ...]:
        return tuple(row for row in self.rows if row.drifted)

    @property
    def clean(self) -> bool:
        return not self.drifted

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "state": self.state,
            "lines": len(self.rows),
            "drifted": len(self.drifted),
            "clean": self.clean,
            "rows": [row.to_dict() for row in self.rows],
        }


def _kind_for(heading_basis: str, heading_rate: int, stored_basis: str, stored_rate: int) -> DriftKind:
    """What changed between the rule that was applied and the rule in force now.

    A licence requirement is not drift: it was checked when the declaration was
    lodged, and the assessment records the outcome. Only the numbers and the basis
    can drift, plus a heading that is no longer in the schedule at all.
    """
    if stored_basis != heading_basis:
        return DriftKind.BASIS_CHANGED
    if stored_rate != heading_rate:
        return DriftKind.RATE_CHANGED
    return DriftKind.UNCHANGED


def build(repos: Repos, number: str) -> DriftReport:
    """Compare one declaration's current assessment with today's schedule."""
    declaration = repos.declarations.require_by_number(number)
    assessment = repos.assessments.current_for_declaration(declaration.id)
    if assessment is None:
        raise DutyloomError(
            ErrorCode.ASSESSMENT_STALE,
            "this declaration has no assessment to check",
            details={"declaration": declaration.number},
        )
    rows: list[DriftRow] = []
    for line in repos.assessments.lines(assessment.id):
        heading = repos.tariff.find_by_code(line.heading_code)
        if heading is None:
            rows.append(
                DriftRow(
                    declaration=declaration.number,
                    line_no=len(rows) + 1,
                    heading=line.heading_code,
                    kind=DriftKind.HEADING_WITHDRAWN,
                    stored_basis=line.basis.value,
                    stored_rate_bp=line.rate_bp,
                    current_basis="",
                    current_rate_bp=0,
                    stored_duty=line.duty,
                )
            )
            continue
        basis = heading.basis.value
        rate = heading.ad_valorem_rate.basis_points if heading.ad_valorem_rate else 0
        rows.append(
            DriftRow(
                declaration=declaration.number,
                line_no=len(rows) + 1,
                heading=line.heading_code,
                kind=_kind_for(basis, rate, line.basis.value, line.rate_bp),
                stored_basis=line.basis.value,
                stored_rate_bp=line.rate_bp,
                current_basis=basis,
                current_rate_bp=rate,
                stored_duty=line.duty,
            )
        )
    return DriftReport(declaration=declaration.number, state=declaration.state.value, rows=tuple(rows))


__all__ = ["DriftKind", "DriftReport", "DriftRow", "build"]
