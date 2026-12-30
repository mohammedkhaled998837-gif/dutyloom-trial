"""Exact money arithmetic.

Money is stored and computed as integer cents. Decimal is used only at the
edges - parsing text and applying a percentage - and any operation that would
produce a fraction of a cent refuses instead of rounding silently. Callers that
genuinely need to distribute a rounded amount use :meth:`Money.allocate`, which
uses largest-remainder so the parts always add back to the whole.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from dutyloom.errors import DutyloomError, ErrorCode

CENT = Decimal("0.01")


def _require_plain_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DutyloomError(
            ErrorCode.INVALID_MONEY,
            f"money amounts are integer cents, got {type(value).__name__}",
            details={"value": repr(value)},
        )
    return value


@dataclass(frozen=True, order=True)
class Money:
    """An exact amount of money in integer cents."""

    cents: int

    def __post_init__(self) -> None:
        _require_plain_int(self.cents)

    @classmethod
    def zero(cls) -> Money:
        return cls(0)

    @classmethod
    def from_decimal(cls, amount: Decimal) -> Money:
        """Convert a Decimal already on the cent grid; refuse a fraction of a cent."""
        scaled = amount * 100
        if scaled != scaled.to_integral_value():
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "amount has a fraction of a cent",
                details={"amount": str(amount)},
            )
        return cls(int(scaled))

    @classmethod
    def parse(cls, text: str, *, allow_negative: bool = False) -> Money:
        """Parse ``"1,234.50"``, ``"-12"`` or ``"$0.99"`` into exact cents."""
        raw = text.strip()
        if not raw:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "amount is empty")
        negative = raw.startswith("-")
        body = raw[1:].strip() if negative else raw
        if negative and not allow_negative:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "negative amount is not allowed here",
                details={"amount": text},
            )
        if body.startswith("$"):
            body = body[1:].strip()
        if body.startswith(("+", "-")):
            raise DutyloomError(
                ErrorCode.INVALID_MONEY, "sign is only allowed once", details={"amount": text}
            )
        if not body:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "amount is empty", details={"amount": text})
        body = _strip_grouping(body, text)
        if body.count(".") > 1:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY, "more than one decimal point", details={"amount": text}
            )
        whole, _, frac = body.partition(".")
        if not whole.isdigit():
            raise DutyloomError(ErrorCode.INVALID_MONEY, "amount is not numeric", details={"amount": text})
        if frac and (not frac.isdigit() or len(frac) > 2):
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "at most two decimal places are allowed",
                details={"amount": text},
            )
        padded = (frac + "00")[:2] if frac else "00"
        cents = int(whole) * 100 + int(padded)
        return cls(-cents if negative else cents)

    def to_decimal(self) -> Decimal:
        return Decimal(self.cents) / 100

    def invoice(self, currency: str) -> str:
        """Keep unconverted amounts in their quoted currency."""
        return self.format(symbol="$" if currency == "USD" else f"{currency} ")

    def format(self, *, symbol: str = "", with_sign: bool = False) -> str:
        """Render as ``1,234.50`` (or ``$1,234.50``) with a sign when asked."""
        if self.cents < 0:
            sign = "-"
        elif with_sign and self.cents > 0:
            sign = "+"
        else:
            sign = ""
        magnitude = abs(self.cents)
        whole, frac = divmod(magnitude, 100)
        return f"{sign}{symbol}{whole:,}.{frac:02d}"

    def __add__(self, other: Money) -> Money:
        _require_money(other)
        return Money(self.cents + other.cents)

    def __sub__(self, other: Money) -> Money:
        _require_money(other)
        return Money(self.cents - other.cents)

    def __neg__(self) -> Money:
        return Money(-self.cents)

    def __abs__(self) -> Money:
        return Money(abs(self.cents))

    def __mul__(self, factor: Decimal) -> Money:
        """Multiply by an exact Decimal factor, refusing a fraction of a cent."""
        if not isinstance(factor, Decimal):
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "multiply money by a Decimal factor",
                details={"factor_type": type(factor).__name__},
            )
        return Money.from_decimal(self.to_decimal() * factor)

    __rmul__ = __mul__

    def percent(self, rate: Decimal, *, rounding: str = ROUND_HALF_UP) -> Money:
        """Apply a rate as a fraction (``0.075`` for 7.5%), rounding to the nearest cent."""
        if not isinstance(rate, Decimal):
            raise DutyloomError(ErrorCode.INVALID_MONEY, "rate must be a Decimal")
        refuse_negative_rate(rate)
        product = self.to_decimal() * rate
        return Money(int(product.quantize(CENT, rounding=rounding) * 100))

    def allocate(self, weights: Sequence[int]) -> list[Money]:
        """Split the amount across weights so the parts sum back exactly."""
        if not weights:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "cannot allocate across zero parts")
        cleaned: list[int] = []
        for weight in weights:
            if isinstance(weight, bool) or not isinstance(weight, int) or weight < 0:
                raise DutyloomError(
                    ErrorCode.INVALID_MONEY,
                    "allocation weights must be non-negative integers",
                    details={"weight": repr(weight)},
                )
            cleaned.append(weight)
        total_weight = sum(cleaned)
        if total_weight == 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "allocation weights sum to zero")
        sign = -1 if self.cents < 0 else 1
        magnitude = abs(self.cents)
        base: list[int] = []
        remainders: list[tuple[int, int]] = []
        for index, weight in enumerate(cleaned):
            share = magnitude * weight
            base.append(share // total_weight)
            remainders.append((share % total_weight, index))
        leftover = magnitude - sum(base)
        for _, index in sorted(remainders, key=lambda pair: (-pair[0], pair[1]))[:leftover]:
            base[index] += 1
        return [Money(sign * value) for value in base]

    def is_zero(self) -> bool:
        return self.cents == 0

    def is_negative(self) -> bool:
        return self.cents < 0

    def __bool__(self) -> bool:
        return self.cents != 0

    def __str__(self) -> str:
        return self.format()


def _refuse_grouping(original: str) -> None:
    """Refuse a number whose thousands separators are not in threes.

    A typed amount is the one number a person writes by hand, and ``1,50`` is a mistake that must
    be refused rather than read as 150. The rule is written here once for both halves of the check.
    """
    raise DutyloomError(
        ErrorCode.INVALID_MONEY,
        "thousands separators are misplaced",
        details={"amount": original},
    )


def _strip_grouping(body: str, original: str) -> str:
    if "," not in body:
        return body
    whole, dot, frac = body.partition(".")
    groups = whole.split(",")
    head, tail = groups[0], groups[1:]
    if not head.isdigit() or not 1 <= len(head) <= 3:
        _refuse_grouping(original)
    for group in tail:
        if len(group) != 3 or not group.isdigit():
            _refuse_grouping(original)
    stripped = "".join(groups)
    return f"{stripped}.{frac}" if dot else stripped


def _require_money(value: object) -> Money:
    if not isinstance(value, Money):
        raise DutyloomError(
            ErrorCode.INVALID_MONEY,
            "arithmetic requires two money amounts",
            details={"other_type": type(value).__name__},
        )
    return value


def total(amounts: Iterable[Money]) -> Money:
    """Sum amounts; the total of nothing is zero."""
    running = Money.zero()
    for amount in amounts:
        running = running + amount
    return running


def parse_rate(text: str) -> Decimal:
    """Parse ``7.5%`` or ``0.075`` into a Decimal fraction below one."""
    raw = text.strip()
    if not raw:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "rate is empty")
    is_percent = raw.endswith("%")
    body = raw[:-1].strip() if is_percent else raw
    try:
        value = Decimal(body)
    except InvalidOperation as exc:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "rate is not numeric", details={"rate": text}) from exc
    refuse_negative_rate(value)
    if is_percent:
        value = value / 100
    if value >= 1:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "rate must be below 100%", details={"rate": text})
    return value


def is_on_cent_grid(amount: Decimal) -> bool:
    """True when the Decimal can be stored without losing money."""
    return (amount * 100) == (amount * 100).to_integral_value()


def refuse_negative_rate(value: object) -> None:
    """Refuse a rate below zero, wherever it came from.

    A rate arrives as text from a command, as a Decimal from a calculation and as basis points
    from the settings store, and each door refused it with its own code and its own wording. It
    is one mistake, so it is one refusal: `INVALID_RATE`, with the rate that was given.
    """
    below = value < 0 if isinstance(value, (int, Decimal)) else False
    if below:
        raise DutyloomError(
            ErrorCode.INVALID_RATE,
            "rate cannot be negative",
            details={"rate": str(value)},
        )


def require_positive(amount: Money, *, what: str = "amount") -> Money:
    """Refuse an amount that would move nothing, naming what the caller was doing.

    A payment, a recovery, a credit refund and a refund claim each refused a zero or negative
    amount with their own sentence. The store that writes the money has to ask the same question
    as the service that plans it, and the store may not import the domain, so the rule lives
    here beside the amount.
    """
    if amount.cents <= 0:
        raise DutyloomError(
            ErrorCode.INVALID_MONEY,
            f"a {what} must be a positive amount",
            details={"amount_cents": amount.cents},
        )
    return amount


def require_not_negative(amount: Money, *, what: str = "amount") -> Money:
    """Refuse an amount below zero, naming what it is: a unit price may be zero but not less."""
    if amount.cents < 0:
        raise DutyloomError(
            ErrorCode.INVALID_MONEY,
            f"{what} cannot be negative",
            details={"amount_cents": amount.cents},
        )
    return amount


def require_currency(value: str) -> str:
    """A currency code: three letters, upper case, nothing else.

    Kept beside the money it names rather than in the domain, because the store that records a
    rate has to ask the same question and the store may not import the domain.
    """
    raw = value.strip().upper()
    if len(raw) != 3 or not raw.isalpha():
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            "currency must be a three-letter code",
            details={"value": value},
        )
    return raw
