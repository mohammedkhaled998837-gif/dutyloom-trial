"""Money, quantities, rates and periods: the exact arithmetic everything else uses."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, parse_rate, total
from dutyloom.periods import DatePeriod, period_covering
from dutyloom.quantity import Quantity, total_quantity
from dutyloom.rates import Rate, blended_rate


class TestMoney:
    def test_parses_grouped_amount(self) -> None:
        assert Money.parse("1,234,567.89").cents == 123_456_789

    def test_parses_single_decimal(self) -> None:
        assert Money.parse("3.5").cents == 350

    def test_parses_negative_when_allowed(self) -> None:
        assert Money.parse("-4.25", allow_negative=True).cents == -425

    def test_refuses_negative_by_default(self) -> None:
        with pytest.raises(DutyloomError):
            Money.parse("-1")

    def test_refuses_fraction_of_a_cent(self) -> None:
        with pytest.raises(DutyloomError):
            Money.parse("0.005")

    def test_refuses_bad_grouping(self) -> None:
        with pytest.raises(DutyloomError):
            Money.parse("1,23.00")

    def test_refuses_float_construction(self) -> None:
        with pytest.raises(DutyloomError):
            Money(1.5)  # type: ignore[arg-type]

    def test_formats_with_symbol(self) -> None:
        assert Money(123_456).format(symbol="$") == "$1,234.56"

    def test_formats_negative(self) -> None:
        assert Money(-500).format(symbol="$") == "-$5.00"

    def test_percent_rounds_half_up(self) -> None:
        assert Money(1005).percent(Decimal("0.1")).cents == 101

    def test_multiply_refuses_fraction(self) -> None:
        with pytest.raises(DutyloomError):
            _ = Money(1) * Decimal("1.5")

    def test_allocate_keeps_the_total(self) -> None:
        parts = Money(100).allocate([1, 1, 1])
        assert [part.cents for part in parts] == [34, 33, 33]
        assert sum(part.cents for part in parts) == 100

    def test_allocate_refuses_zero_weights(self) -> None:
        with pytest.raises(DutyloomError):
            Money(10).allocate([0, 0])

    def test_total_of_empty_is_zero(self) -> None:
        assert total([]) == Money.zero()

    def test_parse_rate_percent(self) -> None:
        assert parse_rate("7.5%") == Decimal("0.075")

    def test_parse_rate_refuses_hundred_percent(self) -> None:
        with pytest.raises(DutyloomError):
            parse_rate("100%")


class TestQuantity:
    def test_parses_three_decimals(self) -> None:
        assert Quantity.parse("1250.125").milli == 1_250_125

    def test_parses_whole(self) -> None:
        assert Quantity.parse("12").milli == 12_000

    def test_refuses_more_than_three_decimals(self) -> None:
        with pytest.raises(DutyloomError):
            Quantity.parse("1.0001")

    def test_refuses_negative(self) -> None:
        with pytest.raises(DutyloomError):
            Quantity.parse("-1")

    def test_refuses_letters(self) -> None:
        with pytest.raises(DutyloomError):
            Quantity.parse("ten")

    def test_formats_trimmed(self) -> None:
        assert Quantity.parse("1250.500").format() == "1,250.5"
        assert Quantity.parse("12").format() == "12"
        assert Quantity.parse("0.75").format() == "0.75"

    def test_subtraction_refuses_negative(self) -> None:
        with pytest.raises(DutyloomError):
            Quantity.of_units(1) - Quantity.of_units(2)

    def test_times_money_rounds(self) -> None:
        assert Quantity.parse("3").times_money(Money(35)).cents == 105

    def test_times_money_fractional_rounds_half_up(self) -> None:
        assert Quantity.parse("0.5").times_money(Money(35)).cents == 18

    def test_times_exact_money_refuses_fraction(self) -> None:
        with pytest.raises(DutyloomError):
            Quantity.parse("0.333").times_exact_money(Money(100))

    def test_total_quantity(self) -> None:
        assert total_quantity([Quantity.parse("1.5"), Quantity.parse("2.5")]).milli == 4000


class TestRate:
    def test_parses_percent(self) -> None:
        assert Rate.parse("12.5%").basis_points == 1250

    def test_parses_fraction(self) -> None:
        assert Rate.parse("0.125").basis_points == 1250

    def test_refuses_finer_than_basis_point(self) -> None:
        with pytest.raises(DutyloomError):
            Rate.parse("0.00001")

    def test_refuses_above_one(self) -> None:
        with pytest.raises(DutyloomError):
            Rate.parse("150%")

    def test_refuses_negative(self) -> None:
        with pytest.raises(DutyloomError):
            Rate.parse("-1%")

    def test_formats_percent(self) -> None:
        assert Rate(1250).format() == "12.5%"
        assert Rate(0).format() == "0%"

    def test_apply_rounds(self) -> None:
        assert Rate(833).apply(Money(10_000)).cents == 833

    def test_blended_rate(self) -> None:
        blended = blended_rate(Rate(200), Rate(1000), Decimal("0.25"))
        assert blended == Decimal("0.08")

    def test_blended_rate_refuses_bad_share(self) -> None:
        with pytest.raises(DutyloomError):
            blended_rate(Rate(0), Rate(100), Decimal("1.5"))


class TestPeriods:
    def test_contains_both_ends(self) -> None:
        period = DatePeriod.of(date(2026, 1, 1), date(2026, 1, 31))
        assert period.contains(date(2026, 1, 1))
        assert period.contains(date(2026, 1, 31))
        assert not period.contains(date(2026, 2, 1))

    def test_refuses_backwards_period(self) -> None:
        with pytest.raises(DutyloomError):
            DatePeriod.of(date(2026, 2, 1), date(2026, 1, 1))

    def test_days_are_inclusive(self) -> None:
        assert DatePeriod.of(date(2026, 1, 1), date(2026, 1, 31)).days() == 31

    def test_overlap(self) -> None:
        first = DatePeriod.of(date(2026, 1, 1), date(2026, 1, 31))
        assert first.overlaps(DatePeriod.of(date(2026, 1, 31), date(2026, 2, 28)))
        assert not first.overlaps(DatePeriod.of(date(2026, 2, 1), date(2026, 2, 28)))

    def test_intersection(self) -> None:
        first = DatePeriod.of(date(2026, 1, 1), date(2026, 1, 31))
        clipped = first.intersection(DatePeriod.of(date(2026, 1, 15), date(2026, 2, 15)))
        assert clipped == DatePeriod.of(date(2026, 1, 15), date(2026, 1, 31))

    def test_lasting(self) -> None:
        assert DatePeriod.lasting(date(2026, 1, 1), 3).end == date(2026, 1, 3)

    def test_is_before_and_after(self) -> None:
        period = DatePeriod.of(date(2026, 1, 1), date(2026, 1, 31))
        assert period.is_before(date(2026, 2, 1))
        assert period.is_after(date(2025, 12, 31))

    def test_quarter_covering(self) -> None:
        period = period_covering(date(2026, 5, 17))
        assert period.start == date(2026, 4, 1)
        assert period.end == date(2026, 6, 30)

    def test_quarter_covering_december(self) -> None:
        period = period_covering(date(2026, 12, 2))
        assert period.start == date(2026, 10, 1)
        assert period.end == date(2026, 12, 31)


@given(st.integers(min_value=0, max_value=10**7))
def test_quantity_round_trip(cents: int) -> None:
    assert Quantity.parse(str(Quantity(cents * 1).format().replace(",", ""))).milli == cents


@given(st.lists(st.integers(min_value=0, max_value=40), min_size=1, max_size=6))
def test_allocating_never_loses_a_cent(weights: list[int]) -> None:
    if sum(weights) == 0:
        return
    parts = Money(999).allocate(weights)
    assert sum(part.cents for part in parts) == 999


def test_period_of_one_day_is_valid() -> None:
    day = date(2026, 1, 1)
    assert DatePeriod.of(day, day).days() == 1
    assert DatePeriod.of(day, day + timedelta(days=0)).contains(day)


def test_error_codes_are_stable_strings() -> None:
    assert ErrorCode.LICENCE_REQUIRED.value == "licence_required"
