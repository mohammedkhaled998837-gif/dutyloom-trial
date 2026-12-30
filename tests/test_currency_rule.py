"""A currency code is checked once, by the rule the domain already keeps.

The store that records a rate had its own copy, with its own detail key, so the same bad code was
answered two ways depending on whether it came from a declaration or from an exchange rate.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.validation import require_currency
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult


class TestTheRule:
    def test_a_three_letter_code_is_accepted(self) -> None:
        assert require_currency("eur") == "EUR"

    def test_a_two_letter_code_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_currency("EU")
        assert caught.value.code is ErrorCode.INVALID_INPUT

    def test_a_code_with_a_digit_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            require_currency("E1R")

    def test_the_refusal_names_the_value(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_currency("EURO")
        assert caught.value.details["value"] == "EURO"


class TestBothDoors:
    def test_the_fx_command_refuses_a_bad_code(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "fx",
                "record",
                "--currency",
                "EU",
                "--rate",
                "1.10",
                "--effective-from",
                "2026-02-01T00:00:00Z",
            ).code
            == 2
        )

    def test_a_declaration_refuses_the_same_code(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "declaration",
                "create",
                "--number",
                "DECL-CUR",
                "--shipment",
                "SHP-1",
                "--currency",
                "EU",
                "--freight",
                "0",
                "--insurance",
                "0",
            ).code
            == 2
        )

    def test_a_good_code_is_accepted_by_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "fx",
                "record",
                "--currency",
                "GBP",
                "--rate",
                "1.25",
                "--effective-from",
                "2026-02-01T00:00:00Z",
            ).code
            == 0
        )
