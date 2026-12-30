"""Finding the account somebody is ringing about.

The phone rings with a name, not a code, and the answer is not only who the trader is: it is
whether they can declare today and where they stand.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestFind:
    def test_a_code_finds_the_trader(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("trader", "find", "ACME"))
        assert payload["found"] == 1
        assert "code" in payload["rows"][0]["matched"]

    def test_a_name_finds_the_trader(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("trader", "find", "acme"))
        assert payload["found"] == 1
        assert "name" in payload["rows"][0]["matched"]

    def test_the_row_says_whether_they_can_declare(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        row = _json(cli("trader", "find", "ACME"))["rows"][0]
        assert row["status"] == "active"
        assert row["can_declare"] is True

    def test_the_row_carries_the_position(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        row = _json(cli("trader", "find", "ACME"))["rows"][0]
        assert row["outstanding"] == "$889.83"
        assert row["net"] == "$889.83"

    def test_a_held_trader_shows_as_unable_to_declare(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "hold", "ACME", "--reason", "documents under review").code == 0
        row = _json(cli("trader", "find", "ACME"))["rows"][0]
        assert row["can_declare"] is False

    def test_nothing_matching_is_an_empty_answer(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("trader", "find", "nobody-by-that-name"))
        assert payload["found"] == 0


class TestRefusals:
    def test_an_empty_search_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("trader", "find", "   ").code != 0

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "find", "ACME", "--limit", "0").code != 0
