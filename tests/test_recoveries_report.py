"""Every recovery of a written-off debt, one per line."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.reports import recoveries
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


def _recover(cli: Callable[..., CliResult], amount: str) -> CliResult:
    return cli(
        "declaration",
        "recover",
        "--declaration",
        "DECL-1",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        "2026-12-28T10:00:00+00:00",
        "--reference",
        "BANK-RECOVER",
    )


class TestRecoveriesReport:
    def test_nothing_recovered_reads_empty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "recoveries"))
        assert payload["rows"] == []
        assert payload["total"] == "$0.00"

    def test_a_recovery_is_listed_with_its_declaration_and_trader(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert _recover(cli, "40.00").code == 0
        payload = _json(cli("report", "recoveries"))
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["amount"] == "$40.00"
        assert row["actor"] == "tester"
        assert payload["total"] == "$40.00"

    def test_two_recoveries_are_two_lines(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert _recover(cli, "40.00").code == 0
        assert _recover(cli, "20.00").code == 0
        payload = _json(cli("report", "recoveries"))
        assert payload["count"] == 2
        assert payload["total"] == "$60.00"

    def test_a_window_leaves_out_what_is_outside_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert _recover(cli, "40.00").code == 0
        payload = _json(cli("report", "recoveries", "--until", "2020-01-01T00:00:00+00:00"))
        assert payload["rows"] == []

    def test_an_instant_that_does_not_parse_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "recoveries", "--since", "not-a-date").code == 2


def _line(trader: str = "ACME", cents: int = 100, day: int = 2) -> recoveries.RecoveryLine:
    return recoveries.RecoveryLine(
        write_off_id="WOF-1",
        declaration="DECL-1",
        trader=trader,
        amount=Money(cents),
        at=datetime(2026, 3, day, tzinfo=UTC),
        actor="tester",
    )


class TestByTraderFold:
    def test_one_row_per_trader(self) -> None:
        rows = recoveries.by_trader([_line(), _line(), _line("BETA")])
        assert {row.trader for row in rows} == {"ACME", "BETA"}

    def test_the_money_adds_up(self) -> None:
        rows = recoveries.by_trader([_line(cents=100), _line(cents=250)])
        assert rows[0].total.cents == 350

    def test_the_largest_total_leads(self) -> None:
        rows = recoveries.by_trader([_line(cents=100), _line("BETA", cents=900)])
        assert rows[0].trader == "BETA"

    def test_the_last_recovery_is_carried(self) -> None:
        rows = recoveries.by_trader([_line(day=2), _line(day=9)])
        assert rows[0].last_at == datetime(2026, 3, 9, tzinfo=UTC)

    def test_nothing_recovered_folds_to_nothing(self) -> None:
        assert recoveries.by_trader([]) == ()


class TestByTraderFlag:
    def test_the_flag_moves_the_rows_to_traders(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert _recover(cli, "40.00").code == 0
        payload = _json(cli("report", "recoveries", "--by-trader"))
        assert payload["grouped_by"] == "trader"
        assert payload["rows"][0]["trader"] == "ACME"
        assert payload["rows"][0]["total"] == "$40.00"

    def test_the_default_lists_each_recovery(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert _recover(cli, "40.00").code == 0
        payload = _json(cli("report", "recoveries"))
        assert payload["grouped_by"] == "recovery"
        assert payload["rows"][0]["write_off"]

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "recoveries"))
        assert isinstance(payload["traders"], list)
