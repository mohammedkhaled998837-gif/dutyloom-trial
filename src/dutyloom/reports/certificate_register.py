"""The preference certificates the book has claimed on, and what each one was worth.

A preference claim is only as good as the certificate behind it: the authority can ask for the
paper years later, and the answer has to be a list of every line claimed on it, what the goods
were, and how much duty the claim saved. Reconstructing that from the declarations one at a time
is the job this report does once.

Two things are read together because they are the same question asked two ways: the register of
certificates actually claimed on, and the claims that have no certificate at all. A line claiming a
program without naming the certificate is the gap an audit finds first, and it is cheap to fix
while the file is still open.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["Certificate", "CertificateRegister", "build"]


@dataclass
class Certificate:
    """One certificate, every line claimed on it, and what the claims were worth."""

    reference: str
    trader: str
    programs: set[str] = field(default_factory=set)
    headings: set[str] = field(default_factory=set)
    declarations: set[str] = field(default_factory=set)
    duty_cents: int = 0
    value_cents: int = 0
    lines: int = 0
    first_used: datetime | None = None
    last_used: datetime | None = None

    @property
    def mixed_programs(self) -> bool:
        return len(self.programs) > 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "certificate": self.reference,
            "trader": self.trader,
            "programs": sorted(self.programs),
            "mixed_programs": self.mixed_programs,
            "headings": sorted(self.headings),
            "declarations": sorted(self.declarations),
            "lines": self.lines,
            "duty": Money(self.duty_cents).format(symbol="$"),
            "customs_value": Money(self.value_cents).format(symbol="$"),
            "first_used": self.first_used.isoformat() if self.first_used else None,
            "last_used": self.last_used.isoformat() if self.last_used else None,
        }


@dataclass
class CertificateRegister:
    """Every certificate claimed on, plus the preference claims with no certificate."""

    certificates: list[Certificate] = field(default_factory=list)
    uncertified: list[dict[str, Any]] = field(default_factory=list)

    @property
    def duty_cents(self) -> int:
        return sum(row.duty_cents for row in self.certificates)

    def to_dict(self, *, limit: int | None = None) -> dict[str, Any]:
        """The register, with how much of it the caller is being shown.

        The counts and the duty are totals over every certificate; only the rows are a page,
        and the page says what it is (docs/lessons.md).
        """
        rows = [row.to_dict() for row in self.certificates]
        gaps = list(self.uncertified)
        shown_rows = rows if limit is None else rows[:limit]
        shown_gaps = gaps if limit is None else gaps[:limit]
        return {
            "certificates": len(self.certificates),
            "duty_covered": Money(self.duty_cents).format(symbol="$"),
            "uncertified": len(self.uncertified),
            "rows_shown": len(shown_rows),
            "rows_total": len(rows),
            "gaps_shown": len(shown_gaps),
            "gaps_total": len(gaps),
            "rows": shown_rows,
            "gaps": shown_gaps,
        }


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    trader_id: str | None = None,
    limit: int | None = None,
) -> CertificateRegister:
    """Read every lodged declaration in the window and gather its preference claims."""
    register = CertificateRegister()
    seen: dict[tuple[str, str], Certificate] = {}
    for declaration in repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=limit)):
        if declaration.lodged_at is None or declaration.void_reason is not None:
            continue
        if since is not None and declaration.lodged_at < since:
            continue
        if until is not None and declaration.lodged_at > until:
            continue
        assessment = repos.assessments.current_for_declaration(declaration.id)
        if assessment is None:
            continue
        trader = repos.traders.get(declaration.trader_id).code
        lines = {line.id: line for line in repos.declarations.lines(declaration.id)}
        for assessed in repos.assessments.lines(assessment.id):
            source = lines.get(assessed.declaration_line_id or "")
            if source is None or source.preference_program_id is None:
                continue
            claimed = repos.programs.get(source.preference_program_id)
            program = claimed.code
            if source.certificate_ref is None:
                # A program that needs no certificate is complete without one; only a claim that
                # owes paper and has none is the gap an audit finds.
                if claimed.requires_certificate:
                    register.uncertified.append(
                        {
                            "declaration": declaration.number,
                            "heading": assessed.heading_code,
                            "program": program,
                            "duty": assessed.duty.format(symbol="$"),
                        }
                    )
                continue
            key = (declaration.trader_id, source.certificate_ref)
            row = seen.get(key)
            if row is None:
                row = Certificate(reference=source.certificate_ref, trader=trader)
                seen[key] = row
            row.programs.add(program)
            row.headings.add(assessed.heading_code)
            row.declarations.add(declaration.number)
            row.duty_cents += assessed.duty.cents
            row.value_cents += assessed.customs_value.cents
            row.lines += 1
            stamped = assessment.created_at
            row.first_used = stamped if row.first_used is None else min(row.first_used, stamped)
            row.last_used = stamped if row.last_used is None else max(row.last_used, stamped)
    register.certificates = sorted(seen.values(), key=lambda row: (-row.duty_cents, row.reference))
    return register
