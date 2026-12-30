"""What duty one line of goods would carry, before there is a declaration.

A trader rings before the goods ship, and the desk answers with the same rules the assessment
uses - without leaving a number in the book for a question nobody declared.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quote(cli: Callable[..., CliResult], *extra: str) -> dict[str, Any]:
    return _json(
        cli(
            "tariff",
            "quote",
            "--heading",
            "8471.30",
            "--quantity",
            "10",
            "--unit-price",
            "900",
            *extra,
        )
    )


class TestQuote:
    def test_the_value_and_the_duty_are_worked_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _quote(cli)
        assert payload["value"] == "$9,000.00"
        assert payload["duty"].startswith("$")
        assert payload["heading"] == "8471.30"

    def test_the_schedule_rate_and_the_rule_are_named(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _quote(cli)
        assert payload["schedule_rate"]
        assert payload["rule"]
        assert payload["basis"]

    def test_nothing_is_written_to_the_book(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quote(cli)
        assert _json(cli("declaration", "list"))["rows"] == []

    def test_a_restricted_heading_says_so(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(
            cli(
                "tariff",
                "quote",
                "--heading",
                "2202.10",
                "--quantity",
                "5",
                "--unit-price",
                "100",
            )
        )
        assert payload["restricted"] is True
        assert payload["licence_authority"]

    def test_an_unknown_program_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "tariff",
                "quote",
                "--heading",
                "8471.30",
                "--quantity",
                "10",
                "--unit-price",
                "900",
                "--program",
                "NOPE",
            ).code
            != 0
        )

    def test_a_quantity_of_zero_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli("tariff", "quote", "--heading", "8471.30", "--quantity", "0", "--unit-price", "900").code != 0
        )

    def test_an_unknown_heading_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli("tariff", "quote", "--heading", "0000.00", "--quantity", "1", "--unit-price", "10").code != 0
        )

    def test_a_negative_price_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert (
            cli("tariff", "quote", "--heading", "8471.30", "--quantity", "1", "--unit-price", "-5").code != 0
        )
