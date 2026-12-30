"""Aging as a matrix: which client owes how much, and for how long."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestAgingMatrix:
    def test_nothing_outstanding_reads_empty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "aging-by-trader"))
        assert payload["rows"] == []
        assert payload["grand_total"] == "$0.00"
        assert payload["buckets"] == ["0-30", "31-60", "61-90", "90+"]

    def test_one_traders_balance_lands_in_its_bucket(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "aging-by-trader"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["0-30"] == lodged["total"]
        assert row["31-60"] == "$0.00"
        assert row["total"] == lodged["total"]
        assert payload["grand_total"] == lodged["total"]

    def test_the_column_totals_add_up_to_the_grand_total(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "aging-by-trader"))
        totals = payload["totals"]
        assert sum(
            int(value.replace("$", "").replace(",", "").split(".")[0]) for value in totals.values()
        ) == int(str(payload["grand_total"]).replace("$", "").replace(",", "").split(".")[0])

    def test_a_part_paid_balance_shows_what_is_left(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "100.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-10T10:00:00+00:00",
        )
        payload = _json(cli("report", "aging-by-trader"))
        assert payload["rows"][0]["total"] != lodged["total"]

    def test_one_trader_can_be_read_alone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("trader", "add", "--code", "OTHER", "--name", "Other Imports").code == 0
        payload = _json(cli("report", "aging-by-trader", "--trader", "ACME"))
        assert payload["traders"] == 1

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "aging-by-trader", "--trader", "NOPE").code == 2
