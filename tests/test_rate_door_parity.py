"""A rate that converts money into nothing is refused the same way everywhere.

Three places checked the same thing and wrote the same refusal out: the valuation helper that
converts a line to USD, the rate parser, and the store that records an FX rate. They all ask
`rates.require_positive_rate` now, so a zero rate is one error with one wording.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.rates import require_positive_rate
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_zero_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_positive_rate(0)
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_a_negative_rate_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_positive_rate(-1)
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_a_positive_rate_passes(self) -> None:
        require_positive_rate(1_100_000)


class TestEveryDoor:
    def test_the_fx_command_refuses_a_zero_rate(self, cli: Callable[..., CliResult]) -> None:
        assert (
            cli(
                "fx",
                "record",
                "--currency",
                "EUR",
                "--rate",
                "0",
                "--effective-from",
                "2026-01-01T00:00:00Z",
            ).code
            != 0
        )

    def test_the_cost_command_refuses_a_zero_rate(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        make.line(number)
        result = cli("declaration", "set-costs", "--declaration", number, "--fx-rate", "0")
        assert result.code != 0

    def test_a_positive_rate_is_recorded(self, cli: Callable[..., CliResult]) -> None:
        assert (
            cli(
                "fx",
                "record",
                "--currency",
                "GBP",
                "--rate",
                "1.27",
                "--effective-from",
                "2026-01-01T00:00:00Z",
            ).code
            == 0
        )
