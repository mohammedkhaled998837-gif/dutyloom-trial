"""Finding the licence a caller is quoting.

A licence is quoted by its reference, but the caller may only know the authority, the heading
or the trader, so the search reads all four and answers what each licence is good for today.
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
    def test_a_reference_finds_the_licence(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("licence", "find", "LIC-9"))
        assert payload["found"] == 1
        assert payload["rows"][0]["licence"] == "LIC-9"

    def test_a_heading_finds_the_licences_covering_it(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("licence", "find", "2202.10"))
        assert payload["found"] == 1
        assert payload["rows"][0]["heading"] == "2202.10"

    def test_a_trader_code_finds_their_licences(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _json(cli("licence", "find", "ACME"))["found"] == 1

    def test_the_row_says_whether_it_is_good_today(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        row = _json(cli("licence", "find", "LIC-9"))["rows"][0]
        assert row["valid_today"] is True
        assert row["revoked"] is False
        assert row["authority"]

    def test_a_revoked_licence_is_not_good_today(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        found = _json(cli("licence", "find", "LIC-9"))
        licence_id = str(found["rows"][0]["id"])
        assert (
            cli("licence", "revoke", "--licence", licence_id, "--reason", "withdrawn by the authority").code
            == 0
        )
        row = _json(cli("licence", "find", "LIC-9"))["rows"][0]
        assert row["revoked"] is True
        assert row["valid_today"] is False

    def test_a_licence_with_nothing_lodged_under_it_says_so(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        row = _json(cli("licence", "find", "LIC-9"))["rows"][0]
        assert row["lines_lodged"] == 0
        assert row["declarations_lodged"] == 0

    def test_nothing_matching_is_an_empty_answer(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _json(cli("licence", "find", "LIC-404"))["found"] == 0


class TestRefusals:
    def test_an_empty_search_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("licence", "find", "  ").code != 0

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("licence", "find", "LIC", "--limit", "0").code != 0
