"""A mistyped thousands separator is refused once, with the amount in the refusal."""

from __future__ import annotations

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money


class TestTheRule:
    def test_a_short_group_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            Money.parse("1,50")
        assert caught.value.code is ErrorCode.INVALID_MONEY

    def test_a_long_group_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            Money.parse("1,2345")

    def test_a_leading_group_that_is_too_long_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            Money.parse("1234,567")

    def test_a_letter_in_a_group_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            Money.parse("1,2x3")

    def test_the_refusal_names_the_amount(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            Money.parse("1,50")
        assert caught.value.details["amount"] == "1,50"

    def test_a_well_grouped_amount_parses(self) -> None:
        assert Money.parse("1,234.50").cents == 123_450

    def test_an_ungrouped_amount_parses(self) -> None:
        assert Money.parse("1234.50").cents == 123_450
