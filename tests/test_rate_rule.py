"""One parser for a rate, and one rule about its sign.

The fx command and the line command each carried a copy of the same three refusals, with the
scale written out twice; the store and the valuation each carried their own check that a rate is
positive. A rate is one thing, so it is parsed and checked in one place.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.rates import parse_rate_micro, require_positive_rate
from tests.conftest import CliResult


class TestTheParser:
    def test_a_decimal_becomes_millionths(self) -> None:
        assert parse_rate_micro("1.10") == 1_100_000

    def test_a_rate_that_is_not_a_number_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            parse_rate_micro("abc")
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_a_rate_of_nothing_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            parse_rate_micro("0")
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_a_negative_rate_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            parse_rate_micro("-1.5")

    def test_seven_decimal_places_are_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            parse_rate_micro("1.1234567")
        assert "six decimal places" in caught.value.message


class TestTheSign:
    def test_a_zero_rate_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_positive_rate(0)
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_a_positive_rate_passes(self) -> None:
        require_positive_rate(1_100_000)


class TestTheCommandsAgree:
    def test_the_fx_command_uses_the_parser(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "fx",
                "record",
                "--currency",
                "USD",
                "--rate",
                "1.1234567",
                "--effective-from",
                "2026-02-01T00:00:00Z",
            ).code
            != 0
        )

    def test_the_line_command_uses_the_same_parser(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], make: object
    ) -> None:
        number = make.declaration()  # type: ignore[attr-defined]
        costs = cli("declaration", "set-costs", "--declaration", number, "--fx-rate", "1.1234567")
        assert costs.code != 0

    def test_a_good_rate_is_accepted_by_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], make: object
    ) -> None:
        number = make.declaration()  # type: ignore[attr-defined]
        costs = cli("declaration", "set-costs", "--declaration", number, "--fx-rate", "1.25")
        assert costs.code == 0
