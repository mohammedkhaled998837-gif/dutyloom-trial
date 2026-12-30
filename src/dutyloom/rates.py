"""Ad valorem rates in basis points.

A rate is stored as an integer number of basis points (1 bp = 0.01%) so that
7.5% is exactly 750 and no float ever touches a duty calculation. Percentages
with finer precision than a basis point are refused, not rounded: a rate the
tool cannot represent exactly is a rate the declarant has to decide about.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, refuse_negative_rate

BASIS_POINTS_PER_UNIT: Final = 10_000
MAX_RATE_BP: Final = 10_000


@dataclass(frozen=True, order=True)
class Rate:
    """An ad valorem rate in basis points."""

    basis_points: int

    def __post_init__(self) -> None:
        if isinstance(self.basis_points, bool) or not isinstance(self.basis_points, int):
            raise DutyloomError(
                ErrorCode.INVALID_RATE,
                f"rates are integer basis points, got {type(self.basis_points).__name__}",
            )
        if not 0 <= self.basis_points <= MAX_RATE_BP:
            raise DutyloomError(
                ErrorCode.INVALID_RATE,
                "rate must be between 0% and 100%",
                details={"basis_points": self.basis_points},
            )

    @classmethod
    def zero(cls) -> Rate:
        return cls(0)

    @classmethod
    def parse(cls, text: str) -> Rate:
        """Parse ``"12.5%"`` or ``"0.125"``; refuse finer precision than one basis point."""
        raw = text.strip()
        if not raw:
            raise DutyloomError(ErrorCode.INVALID_RATE, "rate is empty")
        is_percent = raw.endswith("%")
        body = raw[:-1].strip() if is_percent else raw
        if body.startswith("-"):
            refuse_negative_rate(-1)
        try:
            value = Decimal(body)
        except InvalidOperation as exc:
            raise DutyloomError(
                ErrorCode.INVALID_RATE, "rate is not numeric", details={"value": text}
            ) from exc
        fraction = value / 100 if is_percent else value
        if fraction > 1:
            raise DutyloomError(
                ErrorCode.INVALID_RATE,
                "rate must be at or below 100%",
                details={"value": text},
            )
        scaled = fraction * BASIS_POINTS_PER_UNIT
        if scaled != scaled.to_integral_value():
            raise DutyloomError(
                ErrorCode.INVALID_RATE,
                "rate has finer precision than one basis point",
                details={"value": text},
            )
        return cls(int(scaled))

    def to_decimal(self) -> Decimal:
        return Decimal(self.basis_points) / BASIS_POINTS_PER_UNIT

    def apply(self, amount: Money, *, rounding: str = ROUND_HALF_UP) -> Money:
        """Charge this rate on an amount, rounded to the nearest cent."""
        return amount.percent(self.to_decimal(), rounding=rounding)

    def format(self) -> str:
        percent = self.to_decimal() * 100
        text = format(percent.normalize(), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return f"{text}%"

    def is_zero(self) -> bool:
        return self.basis_points == 0

    def __str__(self) -> str:
        return self.format()


def blended_rate(in_quota: Rate, out_of_quota: Rate, in_quota_share: Decimal) -> Decimal:
    """The effective rate when only part of a quantity fits a quota.

    The result is a Decimal fraction, not a :class:`Rate`, because a blended
    rate is generally not representable in whole basis points; the caller
    applies it to the line value directly.
    """
    if not Decimal(0) <= in_quota_share <= Decimal(1):
        raise DutyloomError(
            ErrorCode.INVALID_RATE,
            "quota share must be between 0 and 1",
            details={"share": str(in_quota_share)},
        )
    return in_quota.to_decimal() * in_quota_share + out_of_quota.to_decimal() * (Decimal(1) - in_quota_share)


RATE_SCALE: Final = 1_000_000


def parse_rate_micro(text: str) -> int:
    """Parse a decimal exchange rate into the integer millionths the store keeps.

    The fx command and the line command each wrote this out - the same three refusals in the same
    order, with the scale written twice. A rate is one thing, so its parser is one function.
    """
    try:
        value = Decimal(text.strip())
    except InvalidOperation as exc:
        raise DutyloomError(ErrorCode.INVALID_RATE, "rate is not a number", details={"value": text}) from exc
    if value <= 0:
        raise DutyloomError(ErrorCode.INVALID_RATE, "rate must be positive", details={"value": text})
    scaled = value * RATE_SCALE
    if scaled != scaled.to_integral_value():
        raise DutyloomError(
            ErrorCode.INVALID_RATE,
            "rate has more than six decimal places",
            details={"value": text},
        )
    return int(scaled)


def require_positive_rate(rate_micro: int) -> None:
    """Refuse a rate that would convert money into nothing or into a negative."""
    if rate_micro <= 0:
        raise DutyloomError(
            ErrorCode.INVALID_RATE,
            "exchange rate must be positive",
            details={"rate_micro": rate_micro},
        )
