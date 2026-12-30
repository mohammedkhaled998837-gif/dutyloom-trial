"""``report amendment-variance``: what each amendment did to the money, and why."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-V", price: str = "100") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptop",
        "--quantity",
        "1",
        "--unit-price",
        price,
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


def _amend_and_relodge(cli: Callable[..., CliResult], number: str, price: str) -> None:
    """Lodge, amend with a reason, change the price and lodge again: two versions."""
    lodged = cli("declaration", "lodge", "--declaration", number)
    assert lodged.code == 0, lodged.text
    amended = cli("declaration", "amend", "--declaration", number, "--reason", "invoice corrected")
    assert amended.code == 0, amended.text
    shown = _json(cli("declaration", "show", "--declaration", number))["rows"][0]
    line_id = str(shown["lines"][0]["id"])
    edited = cli(
        "declaration",
        "edit-line",
        "--declaration",
        number,
        "--line",
        line_id,
        "--unit-price",
        price,
    )
    assert edited.code == 0, edited.text
    again = cli("declaration", "lodge", "--declaration", number)
    assert again.code == 0, again.text


class TestVariance:
    def test_an_unamended_book_has_nothing_to_explain(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "amendment-variance"))
        assert payload["amended"] == 0

    def test_an_amendment_shows_what_the_charge_was_and_is(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _amend_and_relodge(cli, "DECL-V", "200")
        row = _json(cli("report", "amendment-variance"))["rows"][0]
        assert row["declaration"] == "DECL-V"
        assert row["versions"] == 2
        assert row["before"] != row["after"]
        assert row["direction"] == "up"

    def test_the_reason_given_is_carried(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        _amend_and_relodge(cli, "DECL-V", "200")
        payload = _json(cli("report", "amendment-variance"))
        assert payload["rows"][0]["reason"] == "invoice corrected"
        assert payload["by_reason"][0]["reason"] == "invoice corrected"

    def test_the_money_moved_is_totalled(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        _amend_and_relodge(cli, "DECL-V", "200")
        payload = _json(cli("report", "amendment-variance"))
        assert payload["raised"] != "$0.00"
        assert payload["lowered"] == "$0.00"

    def test_the_trader_is_named(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        _amend_and_relodge(cli, "DECL-V", "200")
        payload = _json(cli("report", "amendment-variance", "--trader", "ACME"))
        assert payload["by_trader"][0]["trader"] == "ACME"

    def test_a_voided_declaration_is_left_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _amend_and_relodge(cli, "DECL-V", "200")
        voided = cli("declaration", "void", "--declaration", "DECL-V", "--reason", "cancelled")
        assert voided.code == 0, voided.text
        assert _json(cli("report", "amendment-variance"))["amended"] == 0


class TestRefusals:
    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "amendment-variance", "--limit", "0").code != 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "amendment-variance", "--trader", "NOPE").code != 0

    def test_an_unparseable_instant_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "amendment-variance", "--since", "yesterday").code != 0
