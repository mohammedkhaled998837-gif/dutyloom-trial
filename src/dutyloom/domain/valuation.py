"""Customs valuation: converting to USD and apportioning freight and insurance.

The customs value of a line is its goods value plus its share of the transport,
insurance and other costs recorded on the declaration. Shares are apportioned by
goods value with largest-remainder rounding, so the line values always add back
to the declaration total to the cent - a declaration that does not reconcile is
a declaration a broker cannot lodge.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, total
from dutyloom.rates import require_positive_rate

RATE_SCALE = Decimal(1_000_000)


@dataclass(frozen=True)
class LineValue:
    """One line's value in the declaration currency and in USD."""

    line_id: str
    extended_value: Money
    goods_value_usd: Money
    apportioned_costs_usd: Money

    @property
    def customs_value_usd(self) -> Money:
        return self.goods_value_usd + self.apportioned_costs_usd


@dataclass(frozen=True)
class Valuation:
    """The whole declaration's valuation, line by line."""

    lines: tuple[LineValue, ...]
    goods_total_usd: Money
    costs_total_usd: Money

    @property
    def customs_value_usd(self) -> Money:
        return self.goods_total_usd + self.costs_total_usd

    def for_line(self, line_id: str) -> LineValue:
        for line in self.lines:
            if line.line_id == line_id:
                return line
        raise DutyloomError(
            ErrorCode.NOT_FOUND, "line is not part of this valuation", details={"line_id": line_id}
        )


def convert_to_usd(amount: Money, rate_micro: int) -> Money:
    """Convert an amount in the declaration currency to USD cents."""
    require_positive_rate(rate_micro)
    if amount.cents == 0:
        return Money.zero()
    factor = Decimal(rate_micro) / RATE_SCALE
    return amount.percent(factor, rounding=ROUND_HALF_UP)


def apportion_costs(costs: Money, weights: list[int]) -> list[Money]:
    """Split a cost across lines by weight, never losing a cent."""
    if not weights:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "cannot apportion across zero lines")
    if sum(weights) == 0:
        return costs.allocate([1 for _ in weights])
    return costs.allocate(weights)


def value_declaration(
    lines: list[tuple[str, Money]],
    *,
    freight: Money,
    insurance: Money,
    other_costs: Money,
    rate_micro: int,
) -> Valuation:
    """Value every line and apportion the declaration's costs across them."""
    if not lines:
        raise DutyloomError(ErrorCode.DECLARATION_EMPTY, "a declaration needs at least one line to be valued")
    converted = [(line_id, convert_to_usd(value, rate_micro)) for line_id, value in lines]
    goods_total = total(value for _, value in converted)
    costs_total = convert_to_usd(freight + insurance + other_costs, rate_micro)
    weights = [value.cents for _, value in converted]
    shares = apportion_costs(costs_total, weights) if costs_total.cents else [Money.zero() for _ in converted]
    valued = tuple(
        LineValue(
            line_id=line_id,
            extended_value=original,
            goods_value_usd=converted_value,
            apportioned_costs_usd=share,
        )
        for (line_id, original), (_, converted_value), share in zip(lines, converted, shares, strict=True)
    )
    return Valuation(lines=valued, goods_total_usd=goods_total, costs_total_usd=costs_total)
