"""One line per trader: owed, abandoned, held."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _write_off(cli: Callable[..., CliResult], amount: str) -> None:
    assert (
        cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            amount,
            "--reason",
            "customer gone",
        ).code
        == 0
    )


class TestExposure:
    def test_a_trader_that_owes_nothing_has_no_line(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "exposure"))
        assert payload["rows"] == []
        assert payload["total_outstanding"] == "$0.00"

    def test_an_assessed_declaration_shows_what_is_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "exposure"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["outstanding"] == lodged["total"]
        assert row["declarations"] == 1
        assert row["abandoned"] == "$0.00"
        assert row["credit"] == "$0.00"
        assert payload["total_outstanding"] == lodged["total"]

    def test_an_abandoned_balance_shows_apart_from_what_is_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "exposure"))
        row = payload["rows"][0]
        assert row["abandoned"] == "$100.00"
        assert row["outstanding"] != lodged["total"]
        assert payload["total_abandoned"] == "$100.00"

    def test_a_credit_is_shown_and_netted_only_in_net_due(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "50.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
            "--no-allocate",
        )
        row = _json(cli("report", "exposure"))["rows"][0]
        assert row["credit"] == "$50.00"
        assert row["outstanding"] == lodged["total"]
        assert row["net_due"] != row["outstanding"]

    def test_one_trader_can_be_read_alone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("trader", "add", "--code", "OTHER", "--name", "Other Imports").code == 0
        payload = _json(cli("report", "exposure", "--trader", "ACME"))
        assert payload["traders"] == 1
        assert payload["rows"][0]["trader"] == "ACME"

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "exposure", "--trader", "NOPE").code == 2
