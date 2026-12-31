"""How many declarations the desk handled, month by month."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.reports import volume
from tests.conftest import CliResult
from tests.desk_day import desk_now

NOW = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _this_month() -> str:
    return desk_now().strftime("%Y-%m")


class TestVolumeCommand:
    def test_an_empty_book_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "volume"))
        assert payload["months"] == []
        assert payload["created"] == 0
        assert payload["lodged"] == 0

    def test_a_lodged_declaration_counts_in_this_month(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "volume"))
        assert len(payload["months"]) == 1
        row = payload["months"][0]
        assert row["month"] == _this_month()
        assert row["created"] == 1
        assert row["lodged"] == 1
        assert row["released"] == 0
        assert row["voided"] == 0
        assert payload["created"] == 1
        assert payload["lodged"] == 1

    def test_a_void_counts_in_the_voided_column(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "duplicate").code == 0
        payload = _json(cli("report", "volume"))
        assert payload["voided"] == 1
        assert payload["months"][0]["voided"] == 1

    def test_a_release_counts_in_the_released_column(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"].lstrip("$"),
            "--method",
            "transfer",
            "--received-at",
            desk_now().isoformat(),
        )
        assert paid.code == 0, paid.text
        assert cli("declaration", "release", "--declaration", "DECL-1").code == 0
        payload = _json(cli("report", "volume"))
        assert payload["released"] == 1

    def test_the_rows_are_also_under_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "volume"))
        assert payload["rows"] == payload["months"]

    def test_months_has_to_be_positive(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "volume", "--months", "0").code == 2

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "volume", "--trader", "NOPE").code == 2


def _trader_row(trader: str = "ACME", lodged: int = 1, created: int = 1) -> volume.TraderVolume:
    return volume.TraderVolume(trader=trader, created=created, lodged=lodged, released=lodged, voided=0)


class TestByTraderFold:
    def test_one_row_per_trader(self) -> None:
        rows = volume.VolumeReport(months=(), as_of=NOW, traders=(_trader_row(), _trader_row("BETA"))).traders
        assert {row.trader for row in rows} == {"ACME", "BETA"}

    def test_handled_counts_the_lodged_files(self) -> None:
        assert _trader_row(lodged=3).handled == 3

    def test_the_trader_that_lodged_most_leads(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "volume", "--by-trader"))
        assert payload["rows"][0]["trader"] == "ACME"
        assert payload["rows"][0]["lodged"] >= 1


class TestByTraderFlag:
    def test_the_flag_moves_the_rows_to_traders(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "volume", "--by-trader"))
        assert payload["grouped_by"] == "trader"

    def test_the_default_stays_monthly(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "volume"))
        assert payload["grouped_by"] == "month"
        assert isinstance(payload["months"], list)

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "volume"))
        assert isinstance(payload["traders"], list)
