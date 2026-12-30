"""Declarations and their lines.

A declaration is the legal statement: one trader, one shipment, a currency, the
freight and insurance costs to apportion, and lines of goods. Everything money-
bearing on it is stored in USD cents at the rate recorded on the declaration,
so a later exchange-rate change never rewrites an old assessment.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.spec.common import (
    Row,
    enum_of,
    instant_of,
    int_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import DeclarationState

NUMBER_MAX_LENGTH: Final = 32
DESCRIPTION_MAX_LENGTH: Final = 400
COUNTRY_CODE_LENGTH: Final = 2
CURRENCY_CODE_LENGTH: Final = 3


EDITABLE_STATES: tuple[DeclarationState, ...] = (DeclarationState.DRAFT, DeclarationState.AMENDED)
"""The states in which a declaration's lines may change.

Four report modules and the lodgement batch each listed these two states out, and the
declaration itself listed them again. One list, asked by all of them.
"""


@dataclass(frozen=True)
class Declaration:
    """The declaration header: who, what shipment, which costs, which state."""

    id: str
    number: str
    shipment_id: str
    trader_id: str
    state: DeclarationState
    currency: str
    fx_rate_micro: int
    freight: Money
    insurance: Money
    other_costs: Money
    lodged_at: datetime | None
    released_at: datetime | None
    void_reason: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    held_at: datetime | None = None
    hold_reason: str | None = None
    resume_state: str | None = None

    @property
    def is_held(self) -> bool:
        """True while an inspection is keeping the goods from moving."""
        return self.held_at is not None

    @property
    def owes_the_money(self) -> bool:
        """True while the declaration is one a payment settles.

        Lodged and assessed both owe duty: a declaration paid in full while lodged would
        otherwise never reach paid or be releasable. The payment allocator and the instalment
        collector each listed the two states out.
        """
        return self.state in {DeclarationState.ASSESSED, DeclarationState.LODGED}

    @property
    def is_editable(self) -> bool:
        return self.state in EDITABLE_STATES

    @classmethod
    def from_row(cls, row: Row) -> Declaration:
        return cls(
            id=text_of(row, "id"),
            number=text_of(row, "number"),
            shipment_id=text_of(row, "shipment_id"),
            trader_id=text_of(row, "trader_id"),
            state=enum_of(row, "state", DeclarationState),
            currency=text_of(row, "currency"),
            fx_rate_micro=int_of(row, "fx_rate_micro"),
            freight=Money(int_of(row, "freight_cents")),
            insurance=Money(int_of(row, "insurance_cents")),
            other_costs=Money(int_of(row, "other_costs_cents")),
            lodged_at=optional_instant_of(row, "lodged_at"),
            released_at=optional_instant_of(row, "released_at"),
            void_reason=optional_text_of(row, "void_reason"),
            notes=optional_text_of(row, "notes"),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
            held_at=optional_instant_of(row, "held_at"),
            hold_reason=optional_text_of(row, "hold_reason"),
            resume_state=optional_text_of(row, "resume_state"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "number": self.number,
            "shipment_id": self.shipment_id,
            "trader_id": self.trader_id,
            "state": self.state.value,
            "currency": self.currency,
            "fx_rate": f"{self.fx_rate_micro / 1_000_000:.6f}",
            "freight": self.freight.invoice(self.currency),
            "insurance": self.insurance.invoice(self.currency),
            "other_costs": self.other_costs.invoice(self.currency),
            "lodged_at": self.lodged_at.isoformat() if self.lodged_at else None,
            "released_at": self.released_at.isoformat() if self.released_at else None,
            "void_reason": self.void_reason,
            "notes": self.notes,
            "held_at": self.held_at.isoformat() if self.held_at else None,
            "hold_reason": self.hold_reason,
            "resume_state": self.resume_state,
        }


@dataclass(frozen=True)
class DeclarationDraft:
    """Validated input for opening a declaration."""

    number: str
    shipment_id: str
    trader_id: str
    currency: str
    fx_rate_micro: int
    freight: Money = field(default_factory=Money.zero)
    insurance: Money = field(default_factory=Money.zero)
    other_costs: Money = field(default_factory=Money.zero)
    notes: str | None = None


@dataclass(frozen=True)
class DeclarationLine:
    """One goods line: a heading, a quantity, a unit price and an origin."""

    id: str
    declaration_id: str
    line_no: int
    heading_id: str
    description: str
    quantity: Quantity
    unit_price: Money
    origin_country: str
    preference_program_id: str | None
    certificate_ref: str | None
    licence_ref: str | None
    created_at: datetime
    updated_at: datetime

    @property
    def extended_value(self) -> Money:
        """Quantity times unit price, in the declaration currency."""
        return self.quantity.times_exact_money(self.unit_price)

    @classmethod
    def from_row(cls, row: Row) -> DeclarationLine:
        return cls(
            id=text_of(row, "id"),
            declaration_id=text_of(row, "declaration_id"),
            line_no=int_of(row, "line_no"),
            heading_id=text_of(row, "heading_id"),
            description=text_of(row, "description"),
            quantity=Quantity(int_of(row, "quantity_milli")),
            unit_price=Money(int_of(row, "unit_price_cents")),
            origin_country=text_of(row, "origin_country"),
            preference_program_id=optional_text_of(row, "preference_program_id"),
            certificate_ref=optional_text_of(row, "certificate_ref"),
            licence_ref=optional_text_of(row, "licence_ref"),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "line_no": self.line_no,
            "heading_id": self.heading_id,
            "description": self.description,
            "quantity": self.quantity.format(),
            "unit_price": self.unit_price.format(),
            "extended_value": self.extended_value.format(),
            "origin_country": self.origin_country,
            "preference_program_id": self.preference_program_id,
            "certificate_ref": self.certificate_ref,
            "licence_ref": self.licence_ref,
        }


@dataclass(frozen=True)
class DeclarationLineDraft:
    """Validated input for adding a line."""

    heading_id: str
    description: str
    quantity: Quantity
    unit_price: Money
    origin_country: str
    preference_program_id: str | None = None
    certificate_ref: str | None = None
    licence_ref: str | None = None
