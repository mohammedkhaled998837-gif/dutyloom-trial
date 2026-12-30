"""A rate below zero is one refusal, whatever door it came through.

A rate arrives as text from a command, as a Decimal from a calculation, and as basis points from
the settings store. Each door refused it with its own code and its own wording, so the same typo
answered `invalid_rate` at one door and `invalid_input` at another.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import parse_rate, refuse_negative_rate
from dutyloom.rates import Rate
from tests.conftest import CliResult


class TestTheRule:
    def test_basis_points_below_zero_are_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            refuse_negative_rate(-1)
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_a_negative_decimal_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            refuse_negative_rate(Decimal("-0.5"))
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_zero_is_allowed(self) -> None:
        refuse_negative_rate(0)

    def test_the_refusal_names_the_rate(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            refuse_negative_rate(-25)
        assert caught.value.details["rate"] == "-25"


class TestEveryDoor:
    def test_the_rate_parser_refuses_a_minus(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            Rate.parse("-5%")
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_the_money_parser_refuses_one(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            parse_rate("-0.05")
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_a_negative_fraction_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            refuse_negative_rate(Decimal("-0.1"))
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_the_command_refuses_one(self, cli: Callable[..., CliResult]) -> None:
        result = cli(
            "config",
            "set-late-interest",
            "--rate",
            "-1",
            "--grace-days",
            "5",
        )
        assert result.code == 2
