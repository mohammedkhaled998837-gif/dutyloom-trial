"""Exact quantities.

Duty is charged per unit, and declarations carry fractions: 1,250.5 kg, 0.75
litres. Quantities are therefore stored as integer milli-units - one thousandth
of the heading's unit - so a specific duty can be computed exactly and any
result that would land between cents refuses instead of drifting.

Multiplication by a money rate returns an exact :class:`~dutyloom.money.Money`
only when the product is on the cent grid; callers that must round use
:meth:`Quantity.times_money` with an explicit rounding mode.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import CENT, Money

MILLI: Final = 1000
MAX_DECIMALS: Final = 3


def _refuse_negative(milli: int, *, field: str) -> None:
    """Refuse a quantity below nothing, wherever it came in from.

    Goods cannot be minus five kilos: a negative quantity is a credit note or a typo, and both
    belong to a person, not to a duty calculation. The rule was written three times - on the
    value object, on the parser and on the unit constructor - and one of them said it without
    saying what the number was.
    """
    if milli < 0:
        raise DutyloomError(
            ErrorCode.INVALID_QUANTITY,
            "quantity cannot be negative",
            details={field: milli},
        )


@dataclass(frozen=True, order=True)
class Quantity:
    """An exact quantity in milli-units of the tariff unit."""

    milli: int

    def __post_init__(self) -> None:
        if isinstance(self.milli, bool) or not isinstance(self.milli, int):
            raise DutyloomError(
                ErrorCode.INVALID_QUANTITY,
                f"quantities are integer milli-units, got {type(self.milli).__name__}",
            )
        _refuse_negative(self.milli, field="milli")

    @classmethod
    def zero(cls) -> Quantity:
        return cls(0)

    @classmethod
    def parse(cls, text: str) -> Quantity:
        """Parse ``"1250.5"`` into milli-units, refusing more than three decimals."""
        raw = text.strip()
        if not raw:
            raise DutyloomError(ErrorCode.INVALID_QUANTITY, "quantity is empty")
        if raw.startswith("-"):
            # A signed quantity is refused by the same rule that refuses a negative one: the
            # parser does not get its own wording for the same mistake.
            _refuse_negative(-1, field="value")
        try:
            value = Decimal(raw)
        except InvalidOperation as exc:
            raise DutyloomError(
                ErrorCode.INVALID_QUANTITY,
                "quantity is not numeric",
                details={"value": text},
            ) from exc
        if value < 0:
            _refuse_negative(-1, field="value")
        scaled = value * MILLI
        if scaled != scaled.to_integral_value():
            raise DutyloomError(
                ErrorCode.INVALID_QUANTITY,
                "quantity has more than three decimals",
                details={"value": text},
            )
        return cls(int(scaled))

    @classmethod
    def of_units(cls, units: int) -> Quantity:
        _refuse_negative(units, field="units")
        return cls(units * MILLI)

    def to_decimal(self) -> Decimal:
        return Decimal(self.milli) / MILLI

    def format(self) -> str:
        """Render with the trailing zeros trimmed: ``1250.5``, ``12``, ``0.75``."""
        whole, frac = divmod(self.milli, MILLI)
        if frac == 0:
            return f"{whole:,}"
        digits = f"{frac:03d}".rstrip("0")
        return f"{whole:,}.{digits}"

    def __add__(self, other: Quantity) -> Quantity:
        if not isinstance(other, Quantity):
            raise DutyloomError(ErrorCode.INVALID_QUANTITY, "quantities add to quantities only")
        return Quantity(self.milli + other.milli)

    def __sub__(self, other: Quantity) -> Quantity:
        if not isinstance(other, Quantity):
            raise DutyloomError(ErrorCode.INVALID_QUANTITY, "quantities subtract only quantities")
        if other.milli > self.milli:
            raise DutyloomError(
                ErrorCode.INVALID_QUANTITY,
                "quantity cannot go negative",
                details={"left": self.format(), "right": other.format()},
            )
        return Quantity(self.milli - other.milli)

    def times_money(self, rate: Money, *, rounding: str = ROUND_HALF_UP) -> Money:
        """Charge a per-unit amount for this quantity, rounding to the nearest cent."""
        product = rate.to_decimal() * self.to_decimal()
        return Money(int(product.quantize(CENT, rounding=rounding) * 100))

    def times_exact_money(self, price: Money) -> Money:
        """Value this quantity at a unit price, refusing a fraction of a cent."""
        product = price.to_decimal() * self.to_decimal()
        return Money.from_decimal(product)

    def share_of(self, whole: Money, *, rounding: str = ROUND_HALF_UP) -> Money:
        """This quantity's proportional share of an amount, rounded to the cent."""
        if whole.cents < 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "cannot share a negative amount")
        product = whole.to_decimal() * self.to_decimal()
        return Money(int(product.quantize(CENT, rounding=rounding) * 100))

    def is_zero(self) -> bool:
        return self.milli == 0

    def __bool__(self) -> bool:
        return self.milli != 0

    def __str__(self) -> str:
        return self.format()


def total_quantity(values: list[Quantity]) -> Quantity:
    """Sum quantities; the total of nothing is zero."""
    running = 0
    for value in values:
        running += value.milli
    return Quantity(running)


def min_quantity(left: Quantity, right: Quantity) -> Quantity:
    return left if left.milli <= right.milli else right


def max_quantity(left: Quantity, right: Quantity) -> Quantity:
    return left if left.milli >= right.milli else right
