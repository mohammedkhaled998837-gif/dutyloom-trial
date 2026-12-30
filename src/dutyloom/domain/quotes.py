"""What duty one line of goods would carry, before there is a declaration.

A trader rings before the goods ship: five hundred of something from a named origin, and is it
worth claiming the preference. The desk can answer by opening a declaration and throwing it
away, which leaves a number in the book for a question nobody declared, or by reading the
schedule by hand, which is where the wrong rate comes from.

This quotes the same rules the assessment uses - de minimis, the basis, the floor and the
ceiling, the preference program and the quota open today - and says which of them applied, so
the answer can be shown to the trader and checked later. Nothing is written: a quote is a
question, not a declaration.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.duty import DutyOutcome, PreferenceDecision, QuotaDecision, can_reduce, compute
from dutyloom.domain.validation import require_code, require_country
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.csv_io import read_rows
from dutyloom.money import Money, require_not_negative
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.spec.tariff import Heading

REQUIRED_COLUMNS = ("heading", "quantity", "unit_price")
OPTIONAL_COLUMNS = ("origin", "program", "certificate")

__all__ = ["BatchQuote", "LineQuote", "QuoteService"]


@dataclass(frozen=True)
class LineQuote:
    """One hypothetical line and what the schedule would charge on it."""

    heading: Heading
    quantity: Quantity
    unit_price: Money
    value: Money
    outcome: DutyOutcome
    program: str | None
    note: str | None

    @property
    def effective_rate(self) -> Rate:
        return Rate(self.outcome.rate_bp)

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading.code,
            "description": self.heading.description,
            "unit": self.heading.unit,
            "basis": self.heading.basis.value,
            "schedule_rate": self.heading.ad_valorem_rate.format(),
            "quantity": self.quantity.format(),
            "unit_price": self.unit_price.format(symbol="$"),
            "value": self.value.format(symbol="$"),
            "duty": self.outcome.duty.format(symbol="$"),
            "effective_rate": self.effective_rate.format(),
            "rule": self.outcome.basis.value,
            "quota": None if self.outcome.quota_id is None else self.outcome.quota_id,
            "program": self.program,
            "note": self.note,
            "restricted": self.heading.restricted,
            "licence_authority": self.heading.licence_authority,
        }


@dataclass(frozen=True)
class BatchQuote:
    """A whole invoice quoted line by line, with what the lines come to."""

    file: str
    lines: tuple[LineQuote, ...]

    @property
    def value(self) -> Money:
        return Money(sum(line.value.cents for line in self.lines))

    @property
    def duty(self) -> Money:
        return Money(sum(line.outcome.duty.cents for line in self.lines))

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "lines": len(self.lines),
            "value": self.value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "rows": [line.to_dict() for line in self.lines],
        }


class QuoteService:
    """Answers what one line would be charged, without writing anything."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def quote_line(
        self,
        *,
        heading_code: str,
        quantity: str,
        unit_price: str,
        origin_country: str | None = None,
        program_code: str | None = None,
        certificate_ref: str | None = None,
    ) -> LineQuote:
        """Charge one hypothetical line under today's schedule, preference and quota."""
        heading = self.repos.tariff.require_by_code(require_code(heading_code, field="heading code"))
        amount = Quantity.parse(quantity)
        if amount.is_zero():
            raise DutyloomError(ErrorCode.INVALID_QUANTITY, "a quote needs a positive quantity")
        price = Money.parse(unit_price)
        require_not_negative(price, what="unit price")
        value = amount.times_exact_money(price)
        today = self.repos.today()
        note: str | None = None
        preference: PreferenceDecision | None = None
        origin = (
            require_country(origin_country or "", field="origin country")
            if origin_country is not None or program_code
            else ""
        )
        if program_code:
            program = self.repos.programs.require_by_code(require_code(program_code, field="program code"))
            problem = self._problem(origin, certificate_ref, heading, program)
            if problem is not None:
                note = problem
            else:
                preference = PreferenceDecision(rate=program.reduced_rate, program_code=program.code)
        quota: QuotaDecision | None = None
        open_quota = self.repos.quotas.open_for_heading(heading.id, today)
        if open_quota is not None and not open_quota.remaining().is_zero():
            quota = QuotaDecision(
                quota_id=open_quota.id, rate=open_quota.in_quota_rate, available=open_quota.remaining()
            )
        outcome = compute(heading, value, amount, preference=preference, quota=quota)
        return LineQuote(
            heading=heading,
            quantity=amount,
            unit_price=price,
            value=value,
            outcome=outcome,
            program=None if preference is None else preference.program_code,
            note=note or outcome.note,
        )

    def quote_file(self, path: Path) -> BatchQuote:
        """Quote every line of an invoice-shaped CSV, refusing the row that cannot be read.

        A trader sending a list of goods wants one answer, not twenty commands: the file is read
        row by row and each row quoted by the same rule a single line is, and the totals are the
        sums of the lines rather than a second calculation that could disagree with them.
        """
        rows = read_rows(path, required=REQUIRED_COLUMNS, optional=OPTIONAL_COLUMNS)
        lines: list[LineQuote] = []
        for row in rows:
            try:
                lines.append(
                    self.quote_line(
                        heading_code=row.require("heading"),
                        quantity=row.require("quantity"),
                        unit_price=row.require("unit_price"),
                        origin_country=row.optional("origin"),
                        program_code=row.optional("program"),
                        certificate_ref=row.optional("certificate"),
                    )
                )
            except DutyloomError as exc:
                raise DutyloomError(
                    exc.code,
                    f"row {row.number}: {exc.message}",
                    exit_code=exc.exit_code,
                    details={**exc.details, "row": row.number},
                ) from exc
        return BatchQuote(file=path.name, lines=tuple(lines))

    def _problem(
        self,
        origin: str,
        certificate_ref: str | None,
        heading: Heading,
        program: Any,
    ) -> str | None:
        """The first reason a line would not qualify for its program, if any."""
        today = self.repos.today()
        if not program.active:
            return f"program {program.code} is not active"
        if not program.is_valid_on(today):
            return f"program {program.code} does not cover {today.isoformat()}"
        if not program.covers_origin(origin):
            return f"origin {origin} is outside {program.code}"
        if program.requires_certificate and not (certificate_ref or "").strip():
            return f"program {program.code} needs a certificate reference"
        if not can_reduce(heading, program.reduced_rate):
            return f"program {program.code} does not reduce the rate for this heading"
        return None
