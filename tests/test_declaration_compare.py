"""What an amendment changed, line by line.

An amendment is the moment a trader's bill moves, and "it went up" is not an answer:
the question is which line moved and by how much.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _amend_and_lodge(cli: Callable[..., CliResult], quantity: str) -> None:
    assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "quantity corrected").code == 0
    line_id = str(_json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]["lines"][0]["id"])
    assert (
        cli(
            "declaration",
            "edit-line",
            "--declaration",
            "DECL-1",
            "--line",
            line_id,
            "--quantity",
            quantity,
        ).code
        == 0
    )
    assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0


class TestCompare:
    def test_the_two_versions_are_named(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _amend_and_lodge(cli, "12")
        payload = _json(cli("declaration", "compare", "DECL-1"))
        assert payload["before_version"] == 1
        assert payload["after_version"] == 2

    def test_the_total_moves_up_with_the_quantity(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend_and_lodge(cli, "12")
        payload = _json(cli("declaration", "compare", "DECL-1"))
        assert payload["after_total"] != payload["before_total"]
        assert payload["change"].startswith("$")

    def test_the_changed_line_is_listed(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _amend_and_lodge(cli, "12")
        payload = _json(cli("declaration", "compare", "DECL-1"))
        assert payload["changed_lines"] >= 1
        assert payload["changes"]

    def test_an_explicit_pair_is_honoured(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend_and_lodge(cli, "12")
        payload = _json(cli("declaration", "compare", "DECL-1", "--from", "1", "--to", "2"))
        assert payload["before_version"] == 1
        assert payload["after_version"] == 2

    def test_the_same_quantity_leaves_no_change(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend_and_lodge(cli, "10")
        payload = _json(cli("declaration", "compare", "DECL-1"))
        assert payload["changed_lines"] == 0
        assert payload["change"] == "$0.00"


class TestRefusals:
    def test_one_assessment_has_nothing_to_compare(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "compare", "DECL-1").code != 0

    def test_an_unknown_version_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend_and_lodge(cli, "12")
        assert cli("declaration", "compare", "DECL-1", "--from", "7").code != 0

    def test_the_versions_the_wrong_way_round_are_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend_and_lodge(cli, "12")
        assert cli("declaration", "compare", "DECL-1", "--from", "2", "--to", "1").code != 0

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "compare", "NOPE").code != 0
