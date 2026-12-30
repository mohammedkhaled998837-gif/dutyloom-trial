"""The duty engine.

One declared line in, one duty amount and the rule that produced it out. The
engine is pure: it is handed a heading, a value, a quantity and whatever
preference or quota decision the caller already resolved, and it never reads the
database.

Precedence is deliberate and documented:

1. A heading with a ``de_minimis`` threshold charges nothing at or below it.
2. A tariff quota, when the line sits inside an open quota, charges the in-quota
   rate on the part of the quantity that still fits and the normal rate on the
   remainder. The value is split in the same proportion as the quantity.
3. A preference program, when the line is eligible, replaces the normal rate on
   whatever the quota did not already cover.
4. The heading's minimum and maximum duty clamp the normal duty only. A
   preference wiped out by a minimum would not be a preference.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.quantity import Quantity, min_quantity
from dutyloom.rates import Rate
from dutyloom.spec.enums import DutyBasis, RateApplied
from dutyloom.spec.programs import PreferenceProgram, Quota
from dutyloom.spec.tariff import Heading


@dataclass(frozen=True)
class DutyOutcome:
    """The duty charged on one line, and why."""

    duty: Money
    basis: RateApplied
    rate_bp: int
    quota_quantity: Quantity = field(default_factory=lambda: Quantity(0))
    quota_id: str | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "duty": self.duty.format(symbol="$"),
            "basis": self.basis.value,
            "rate": Rate(self.rate_bp).format(),
            "quota_quantity": self.quota_quantity.format(),
            "quota_id": self.quota_id,
            "note": self.note,
        }


@dataclass(frozen=True)
class PreferenceDecision:
    """A resolved eligibility decision for one line."""

    rate: Rate
    program_code: str


@dataclass(frozen=True)
class QuotaDecision:
    """A resolved quota decision: which quota, and how much of it is left."""

    quota_id: str
    rate: Rate
    available: Quantity


def _normal_rule(heading: Heading, value: Money, quantity: Quantity) -> tuple[Money, RateApplied]:
    """Select the amount and its rule together, retaining ad valorem on ties."""
    if heading.basis is DutyBasis.SPECIFIC:
        return quantity.times_money(heading.specific_rate), RateApplied.SPECIFIC
    ad = heading.ad_valorem_rate.apply(value)
    if heading.basis is not DutyBasis.AD_VALOREM:
        specific = quantity.times_money(heading.specific_rate)
        if (heading.basis is DutyBasis.COMPOUND_MAX and specific > ad) or (
            heading.basis is DutyBasis.COMPOUND_MIN and specific < ad
        ):
            return specific, RateApplied.SPECIFIC
    return ad, RateApplied.AD_VALOREM


def base_duty(heading: Heading, value: Money, quantity: Quantity) -> Money:
    """The normal duty before the heading limits."""
    return _normal_rule(heading, value, quantity)[0]


def can_reduce(heading: Heading, rate: Rate) -> bool:
    """A simple percentage can be compared directly only without a minimum."""
    return (
        heading.min_duty is not None
        or heading.basis is not DutyBasis.AD_VALOREM
        or rate.basis_points < heading.ad_valorem_rate.basis_points
    )


def preference_problem(
    day: date,
    origin: str,
    certificate_ref: str | None,
    heading: Heading,
    program: PreferenceProgram,
) -> str | None:
    """The first reason a line does not qualify for its program, if any."""
    code = program.code
    if not program.active:
        return f"program {code} is not active"
    if not program.is_valid_on(day):
        return f"program {code} does not cover {day.isoformat()}"
    if not program.covers_origin(origin):
        return f"origin {origin} is outside {code}"
    if program.requires_certificate and not (certificate_ref or "").strip():
        return f"program {code} needs a certificate reference"
    if not can_reduce(heading, program.reduced_rate):
        return f"program {code} does not reduce the rate for this heading"
    return None


def preferential_duty(preference: PreferenceDecision, value: Money, normal: Money) -> Money:
    """Only the normal comparator carries the heading limits."""
    return min_money(preference.rate.apply(value), normal)


def clamp(heading: Heading, duty: Money) -> Money:
    """Apply the heading's minimum and maximum duty."""
    if heading.min_duty is not None and duty.cents < heading.min_duty.cents:
        return heading.min_duty
    if heading.max_duty is not None and duty.cents > heading.max_duty.cents:
        return heading.max_duty
    return duty


def quota_lowers_the_charge(heading: Heading, quota: Quota) -> bool:
    """Whether drawing on this quota makes the line cheaper than the heading's own rate.

    The rule used to live in two callers and compare basis points to basis points, which is right for
    an ad valorem heading and meaningless for a specific one: a specific duty has no ad valorem rate,
    so every in-quota rate looked equal to it and the quota was never used. A rate that is certainly
    lower for a specific heading is free, and that is the case worth honouring - the alternative is a
    quota that silently does nothing.
    """
    if heading.basis is DutyBasis.SPECIFIC:
        return quota.in_quota_rate.basis_points == 0
    return quota.in_quota_rate.basis_points < heading.ad_valorem_rate.basis_points


def compute(
    heading: Heading,
    value: Money,
    quantity: Quantity,
    *,
    preference: PreferenceDecision | None = None,
    quota: QuotaDecision | None = None,
) -> DutyOutcome:
    """Charge duty on one line, honouring de minimis, quota and preference."""
    if heading.de_minimis is not None and value.cents <= heading.de_minimis.cents:
        return DutyOutcome(
            duty=Money.zero(),
            basis=RateApplied.DE_MINIMIS,
            rate_bp=0,
            note=(f"value at or below the de minimis threshold of {heading.de_minimis.format(symbol='$')}"),
        )
    base, basis = _normal_rule(heading, value, quantity)
    normal = clamp(heading, base)
    if quota is not None and quota.available.milli > 0:
        return _apply_quota(value, quantity, normal, preference, quota)
    if preference is not None:
        chosen = preferential_duty(preference, value, normal)
        return DutyOutcome(
            duty=chosen,
            basis=RateApplied.PREFERENCE,
            rate_bp=preference.rate.basis_points,
            note=f"preference program {preference.program_code}",
        )
    return DutyOutcome(
        duty=normal,
        basis=basis,
        rate_bp=0 if basis is RateApplied.SPECIFIC else heading.ad_valorem_rate.basis_points,
    )


def _apply_quota(
    value: Money,
    quantity: Quantity,
    normal: Money,
    preference: PreferenceDecision | None,
    quota: QuotaDecision,
) -> DutyOutcome:
    in_quota_quantity = min_quantity(quantity, quota.available)
    out_quota_quantity = Quantity(quantity.milli - in_quota_quantity.milli)
    in_quota_value, out_quota_value = value.allocate([in_quota_quantity.milli, out_quota_quantity.milli])
    in_quota_duty = quota.rate.apply(in_quota_value)
    if out_quota_quantity.milli == 0:
        out_quota_duty = Money.zero()
    elif preference is not None:
        out_quota_duty = preferential_duty(preference, out_quota_value, normal)
    else:
        share = _proportion(out_quota_quantity, quantity)
        out_quota_duty = Money(int((Decimal(normal.cents) * share).to_integral_value()))
    note = f"quota {quota.quota_id}: {in_quota_quantity.format()} at {quota.rate.format()}"
    if preference is not None and out_quota_quantity.milli > 0:
        note = f"{note}; remainder at preference {preference.rate.format()}"
    return DutyOutcome(
        duty=in_quota_duty + out_quota_duty,
        basis=RateApplied.QUOTA,
        rate_bp=quota.rate.basis_points,
        quota_quantity=in_quota_quantity,
        quota_id=quota.quota_id,
        note=note,
    )


def _proportion(part: Quantity, whole: Quantity) -> Decimal:
    if whole.milli == 0:
        raise DutyloomError(ErrorCode.INVALID_QUANTITY, "cannot take a proportion of a zero quantity")
    return Decimal(part.milli) / Decimal(whole.milli)


def min_money(left: Money, right: Money) -> Money:
    return left if left.cents <= right.cents else right


def exempt() -> DutyOutcome:
    """A line that is exempt by policy rather than by tariff arithmetic."""
    return DutyOutcome(duty=Money.zero(), basis=RateApplied.EXEMPT, rate_bp=0)
