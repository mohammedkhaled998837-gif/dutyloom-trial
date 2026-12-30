"""Preference programs and tariff quotas.

A preference program waives or reduces duty for goods that meet an origin rule
and carry a certificate. A quota lets a quantity into a reduced rate until the
period's limit is used up; the engine allocates in lodgement order and splits a
line when only part of it still fits, charging the in-quota rate on the part
that fits and the heading's normal rate on the remainder.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Final

from dutyloom.periods import DatePeriod
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.spec.common import (
    Row,
    bool_of,
    enum_of,
    instant_of,
    int_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import QuotaState

CODE_MAX_LENGTH: Final = 24
NAME_MAX_LENGTH: Final = 160


@dataclass(frozen=True)
class PreferenceProgram:
    """An origin-based reduction with its own eligibility conditions."""

    id: str
    code: str
    name: str
    agreement: str
    reduced_rate: Rate
    requires_certificate: bool
    origin_countries: tuple[str, ...]
    valid_from: DatePeriod
    active: bool
    created_at: datetime
    updated_at: datetime

    def covers_origin(self, origin: str) -> bool:
        return origin.strip().upper() in {country.upper() for country in self.origin_countries}

    def is_valid_on(self, day: date) -> bool:
        return self.active and self.valid_from.contains(day)

    @classmethod
    def from_row(cls, row: Row) -> PreferenceProgram:
        origins = text_of(row, "origin_countries")
        return cls(
            id=text_of(row, "id"),
            code=text_of(row, "code"),
            name=text_of(row, "name"),
            agreement=text_of(row, "agreement"),
            reduced_rate=Rate(int_of(row, "reduced_rate_bp")),
            requires_certificate=bool_of(row, "requires_certificate"),
            origin_countries=tuple(part for part in origins.split(",") if part),
            valid_from=DatePeriod.parse(text_of(row, "valid_from"), text_of(row, "valid_to")),
            active=bool_of(row, "active"),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
        )

    def days_left(self, day: date) -> int:
        """Whole days until the program's period ends, negative once it has."""
        return (self.valid_from.end - day).days

    def usable_on(self, day: date) -> bool:
        """Active and inside its period: the question a line claiming it asks."""
        return self.active and self.valid_from.contains(day)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "agreement": self.agreement,
            "reduced_rate": self.reduced_rate.format(),
            "requires_certificate": self.requires_certificate,
            "origin_countries": list(self.origin_countries),
            "valid_from": self.valid_from.start.isoformat(),
            "valid_to": self.valid_from.end.isoformat(),
            "active": self.active,
        }


@dataclass(frozen=True)
class PreferenceProgramDraft:
    """Validated input for registering a program."""

    code: str
    name: str
    agreement: str
    reduced_rate: Rate
    requires_certificate: bool
    origin_countries: tuple[str, ...]
    valid_from: DatePeriod
    active: bool = True


@dataclass(frozen=True)
class Quota:
    """A quantity-limited reduced rate for one heading inside a period."""

    id: str
    program_id: str | None
    heading_id: str
    period: DatePeriod
    limit_quantity: Quantity
    used_quantity: Quantity
    in_quota_rate: Rate
    state: QuotaState
    created_at: datetime
    updated_at: datetime

    def remaining(self) -> Quantity:
        if self.used_quantity.milli >= self.limit_quantity.milli:
            return Quantity.zero()
        return Quantity(self.limit_quantity.milli - self.used_quantity.milli)

    def is_open_on(self, day: date) -> bool:
        return self.state is QuotaState.OPEN and self.period.contains(day)

    @classmethod
    def from_row(cls, row: Row) -> Quota:
        return cls(
            id=text_of(row, "id"),
            program_id=optional_text_of(row, "program_id"),
            heading_id=text_of(row, "heading_id"),
            period=DatePeriod.parse(text_of(row, "period_start"), text_of(row, "period_end")),
            limit_quantity=Quantity(int_of(row, "limit_milli")),
            used_quantity=Quantity(int_of(row, "used_milli")),
            in_quota_rate=Rate(int_of(row, "in_quota_bp")),
            state=enum_of(row, "state", QuotaState),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "program_id": self.program_id,
            "heading_id": self.heading_id,
            "period_start": self.period.start.isoformat(),
            "period_end": self.period.end.isoformat(),
            "limit_quantity": self.limit_quantity.format(),
            "used_quantity": self.used_quantity.format(),
            "remaining_quantity": self.remaining().format(),
            "in_quota_rate": self.in_quota_rate.format(),
            "state": self.state.value,
        }


@dataclass(frozen=True)
class QuotaDraft:
    """Validated input for opening a quota."""

    heading_id: str
    period: DatePeriod
    limit_quantity: Quantity
    in_quota_rate: Rate
    program_id: str | None = None
