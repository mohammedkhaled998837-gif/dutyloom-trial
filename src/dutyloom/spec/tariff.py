"""The tariff schedule: headings, their duty basis and their restrictions.

A heading is configuration, not code. The tool ships no national schedule;
an operator imports one (see :mod:`dutyloom.io.tariff_import`) and the engine
computes from whatever the schedule says.

Duty is expressed three ways and a heading picks exactly one:

* ``ad_valorem`` - a rate in basis points on the customs value,
* ``specific`` - a fixed amount per unit of quantity,
* ``compound_max`` / ``compound_min`` - both, with the larger or the smaller
  of the two charged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.spec.common import (
    Row,
    bool_of,
    enum_of,
    instant_of,
    int_of,
    optional_int_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import DutyBasis

CODE_MAX_LENGTH: Final = 16
DESCRIPTION_MAX_LENGTH: Final = 400


@dataclass(frozen=True)
class Heading:
    """One line of the tariff schedule."""

    id: str
    code: str
    description: str
    unit: str
    basis: DutyBasis
    ad_valorem_rate: Rate
    specific_rate: Money
    min_duty: Money | None
    max_duty: Money | None
    restricted: bool
    licence_authority: str | None
    de_minimis: Money | None
    created_at: datetime
    updated_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "description": self.description,
            "unit": self.unit,
            "basis": self.basis.value,
            "ad_valorem_rate": self.ad_valorem_rate.format(),
            "specific_rate": self.specific_rate.format(symbol="$"),
            "min_duty": self.min_duty.format(symbol="$") if self.min_duty else None,
            "max_duty": self.max_duty.format(symbol="$") if self.max_duty else None,
            "restricted": self.restricted,
            "licence_authority": self.licence_authority,
            "de_minimis": self.de_minimis.format(symbol="$") if self.de_minimis else None,
        }

    @classmethod
    def from_row(cls, row: Row) -> Heading:
        min_raw = optional_int_of(row, "min_duty_cents")
        max_raw = optional_int_of(row, "max_duty_cents")
        de_minimis_raw = optional_int_of(row, "de_minimis_cents")
        return cls(
            id=text_of(row, "id"),
            code=text_of(row, "code"),
            description=text_of(row, "description"),
            unit=text_of(row, "unit"),
            basis=enum_of(row, "basis", DutyBasis),
            ad_valorem_rate=Rate(int_of(row, "ad_valorem_bp")),
            specific_rate=Money(int_of(row, "specific_rate_cents")),
            min_duty=Money(min_raw) if min_raw is not None else None,
            max_duty=Money(max_raw) if max_raw is not None else None,
            restricted=bool_of(row, "restricted"),
            licence_authority=optional_text_of(row, "licence_authority"),
            de_minimis=Money(de_minimis_raw) if de_minimis_raw is not None else None,
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
        )


@dataclass(frozen=True)
class HeadingDraft:
    """Validated input for adding a heading to the schedule."""

    code: str
    description: str
    unit: str
    basis: DutyBasis
    ad_valorem_rate: Rate | None = None
    specific_rate: Money | None = None
    min_duty: Money | None = None
    max_duty: Money | None = None
    restricted: bool = False
    licence_authority: str | None = None
    de_minimis: Money | None = None


@dataclass(frozen=True)
class TariffLineInput:
    """One declared line as the duty engine needs to see it.

    This is the boundary object between the store and
    :mod:`dutyloom.domain.duty`: the engine never reads the database, it is
    handed a heading, a value and a quantity.
    """

    heading: Heading
    customs_value: Money
    quantity: Quantity
    origin: str
    preference_rate: Rate | None = None
    quota_rate: Rate | None = None
    quota_quantity_available: Quantity | None = None
