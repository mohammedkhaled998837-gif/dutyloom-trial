"""A quantity below nothing is refused once, and the refusal says what the number was."""

from __future__ import annotations

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.quantity import Quantity


class TestTheRule:
    def test_the_value_object_refuses_it(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            Quantity(-1)
        assert caught.value.code is ErrorCode.INVALID_QUANTITY

    def test_the_parser_refuses_it(self) -> None:
        with pytest.raises(DutyloomError):
            Quantity.parse("-5")

    def test_the_unit_constructor_refuses_it(self) -> None:
        with pytest.raises(DutyloomError):
            Quantity.of_units(-2)

    def test_every_door_says_the_same_thing(self) -> None:
        messages = set()
        for call in (
            lambda: Quantity(-1),
            lambda: Quantity.parse("-5"),
            lambda: Quantity.of_units(-2),
        ):
            with pytest.raises(DutyloomError) as caught:
                call()
            messages.add(caught.value.message)
        assert messages == {"quantity cannot be negative"}

    def test_the_refusal_names_the_number(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            Quantity(-7)
        assert caught.value.details["milli"] == -7

    def test_zero_is_allowed(self) -> None:
        assert Quantity(0).milli == 0

    def test_a_positive_quantity_parses(self) -> None:
        assert Quantity.parse("1250.5").milli == 1_250_500
