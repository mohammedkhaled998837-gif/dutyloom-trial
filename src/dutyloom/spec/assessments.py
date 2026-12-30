"""Assessments: the computed duty on a declaration, versioned.

Every time a lodged declaration is amended, a new assessment is built and the
previous one is superseded rather than overwritten. The delta between versions
is what the trader is billed or refunded, and the old version stays readable so
an audit can reconstruct exactly what was charged when.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.spec.common import (
    Row,
    enum_of,
    instant_of,
    int_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import AssessmentState, RateApplied


@dataclass(frozen=True)
class Assessment:
    """The totals of one computed version of a declaration."""

    id: str
    declaration_id: str
    version: int
    state: AssessmentState
    customs_value: Money
    duty: Money
    tax: Money
    fees: Money
    total: Money
    superseded_by: str | None
    created_at: datetime
    reason: str | None = None

    @property
    def is_current(self) -> bool:
        return self.state in {AssessmentState.DRAFT, AssessmentState.FINAL}

    @classmethod
    def from_row(cls, row: Row) -> Assessment:
        return cls(
            id=text_of(row, "id"),
            declaration_id=text_of(row, "declaration_id"),
            version=int_of(row, "version"),
            state=enum_of(row, "state", AssessmentState),
            customs_value=Money(int_of(row, "customs_value_cents")),
            duty=Money(int_of(row, "duty_cents")),
            tax=Money(int_of(row, "tax_cents")),
            fees=Money(int_of(row, "fees_cents")),
            total=Money(int_of(row, "total_cents")),
            superseded_by=optional_text_of(row, "superseded_by"),
            created_at=instant_of(row, "created_at"),
            reason=optional_text_of(row, "reason"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "declaration_id": self.declaration_id,
            "version": self.version,
            "state": self.state.value,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
            "fees": self.fees.format(symbol="$"),
            "total": self.total.format(symbol="$"),
            "superseded_by": self.superseded_by,
            "created_at": self.created_at.isoformat(),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class AssessmentLine:
    """One line of an assessment, with the rule that produced its duty."""

    id: str
    assessment_id: str
    declaration_line_id: str | None
    heading_code: str
    description: str
    quantity: Quantity
    customs_value: Money
    duty: Money
    tax: Money
    basis: RateApplied
    rate_bp: int
    quota_quantity: Quantity
    quota_id: str | None
    note: str | None
    licence_ref: str | None = None

    @classmethod
    def from_row(cls, row: Row) -> AssessmentLine:
        return cls(
            id=text_of(row, "id"),
            assessment_id=text_of(row, "assessment_id"),
            declaration_line_id=optional_text_of(row, "declaration_line_id"),
            heading_code=text_of(row, "heading_code"),
            description=text_of(row, "description"),
            quantity=Quantity(int_of(row, "quantity_milli")),
            customs_value=Money(int_of(row, "customs_value_cents")),
            duty=Money(int_of(row, "duty_cents")),
            tax=Money(int_of(row, "tax_cents")),
            basis=enum_of(row, "basis", RateApplied),
            rate_bp=int_of(row, "rate_bp"),
            quota_quantity=Quantity(int_of(row, "quota_quantity_milli")),
            quota_id=optional_text_of(row, "quota_id"),
            note=optional_text_of(row, "note"),
            licence_ref=optional_text_of(row, "licence_ref"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "declaration_line_id": self.declaration_line_id,
            "heading": self.heading_code,
            "description": self.description,
            "quantity": self.quantity.format(),
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
            "basis": self.basis.value,
            "rate": Rate(self.rate_bp).format(),
            "quota_quantity": self.quota_quantity.format(),
            "quota_id": self.quota_id,
            "note": self.note,
            "licence_ref": self.licence_ref,
        }


@dataclass(frozen=True)
class AssessmentTotals:
    """The four money figures an assessment carries.

    The customs value is what the goods are worth; it is not money owed to anyone.
    Charging it would make every balance, statement and forecast treat the cargo as
    a debt, so the total that is payable is duty plus tax plus fees, and the value
    stays alongside it for the record.
    """

    customs_value: Money
    duty: Money
    tax: Money
    fees: Money

    @property
    def total(self) -> Money:
        return self.duty + self.tax + self.fees

    def to_dict(self) -> dict[str, str]:
        return {
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
            "fees": self.fees.format(symbol="$"),
            "total": self.total.format(symbol="$"),
        }


@dataclass(frozen=True)
class AssessmentDelta:
    """What changed between two versions of an assessment."""

    previous: Assessment | None
    current: Assessment

    @property
    def duty_change(self) -> Money:
        if self.previous is None:
            return self.current.duty
        return self.current.duty - self.previous.duty

    @property
    def total_change(self) -> Money:
        if self.previous is None:
            return self.current.total
        return self.current.total - self.previous.total

    def to_dict(self) -> dict[str, Any]:
        return {
            "previous_version": self.previous.version if self.previous else None,
            "current_version": self.current.version,
            "duty_change": self.duty_change.format(symbol="$", with_sign=True),
            "total_change": self.total_change.format(symbol="$", with_sign=True),
        }


@dataclass(frozen=True)
class MonthTotals:
    """One month of assessed money, as the store counted it."""

    month: str
    declarations: int
    customs_value: Money
    duty: Money
    tax: Money
    fees: Money

    @classmethod
    def from_row(cls, row: Row) -> MonthTotals:
        return cls(
            month=text_of(row, "month"),
            declarations=int(row["declarations"]),
            customs_value=Money(int(row["value_cents"] or 0)),
            duty=Money(int(row["duty_cents"] or 0)),
            tax=Money(int(row["tax_cents"] or 0)),
            fees=Money(int(row["fees_cents"] or 0)),
        )


@dataclass(frozen=True)
class HeadingTotals:
    """One heading's share of the duty in a window."""

    heading_code: str
    description: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    tax: Money

    @classmethod
    def from_row(cls, row: Row) -> HeadingTotals:
        return cls(
            heading_code=text_of(row, "heading_code"),
            description=str(row["description"] or ""),
            declarations=int(row["declarations"]),
            lines=int(row["lines"]),
            customs_value=Money(int(row["value_cents"] or 0)),
            duty=Money(int(row["duty_cents"] or 0)),
            tax=Money(int(row["tax_cents"] or 0)),
        )


@dataclass(frozen=True)
class QuotaTotals:
    """What one tariff quota carried in a window."""

    quota_id: str
    heading_code: str
    declarations: int
    lines: int
    quantity_milli: int
    customs_value: Money
    duty: Money
    tax: Money

    @classmethod
    def from_row(cls, row: Row) -> QuotaTotals:
        return cls(
            quota_id=text_of(row, "quota_id"),
            heading_code=str(row["heading_code"] or ""),
            declarations=int(row["declarations"]),
            lines=int(row["lines"]),
            quantity_milli=int(row["quantity_milli"] or 0),
            customs_value=Money(int(row["value_cents"] or 0)),
            duty=Money(int(row["duty_cents"] or 0)),
            tax=Money(int(row["tax_cents"] or 0)),
        )


@dataclass(frozen=True)
class LicenceTotals:
    """What one import licence carried in a window."""

    licence_ref: str
    trader_code: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    tax: Money

    @classmethod
    def from_row(cls, row: Row) -> LicenceTotals:
        return cls(
            licence_ref=text_of(row, "licence_ref"),
            trader_code=str(row["trader_code"] or ""),
            declarations=int(row["declarations"]),
            lines=int(row["lines"]),
            customs_value=Money(int(row["value_cents"] or 0)),
            duty=Money(int(row["duty_cents"] or 0)),
            tax=Money(int(row["tax_cents"] or 0)),
        )


@dataclass(frozen=True)
class OriginTotals:
    """One origin country's share of the duty in a window."""

    origin_country: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    tax: Money
    preferred_lines: int

    @classmethod
    def from_row(cls, row: Row) -> OriginTotals:
        return cls(
            origin_country=text_of(row, "origin_country"),
            declarations=int(row["declarations"]),
            lines=int(row["lines"]),
            customs_value=Money(int(row["value_cents"] or 0)),
            duty=Money(int(row["duty_cents"] or 0)),
            tax=Money(int(row["tax_cents"] or 0)),
            preferred_lines=int(row["preferred_lines"] or 0),
        )


@dataclass(frozen=True)
class ProgramTotals:
    """One preference program's share of the duty in a window.

    ``lines`` and ``duty`` are zero for a program nobody claimed, which is the point of
    listing it: the register is not a record of what happened, it is what was available.
    """

    code: str
    name: str
    agreement: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    last_claimed_at: datetime | None

    @classmethod
    def from_row(cls, row: Row) -> ProgramTotals:
        return cls(
            code=text_of(row, "code"),
            name=str(row["name"] or ""),
            agreement=str(row["agreement"] or ""),
            declarations=int(row["declarations"] or 0),
            lines=int(row["lines"] or 0),
            customs_value=Money(int(row["value_cents"] or 0)),
            duty=Money(int(row["duty_cents"] or 0)),
            last_claimed_at=optional_instant_of(row, "last_claimed_at"),
        )
