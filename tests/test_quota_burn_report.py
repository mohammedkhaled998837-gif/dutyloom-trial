"""Quota burn: how long the room left on each quota lasts at the rate it is being used."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quota(cli: Callable[..., CliResult], *, limit: str = "1000", rate: str = "0%") -> None:
    opened = cli(
        "quota",
        "open",
        "--heading",
        "8471.30",
        "--from",
        "2026-01-01",
        "--to",
        "2026-12-31",
        "--limit",
        limit,
        "--rate",
        rate,
    )
    assert opened.code == 0, opened.text


def _declare(cli: Callable[..., CliResult], number: str, quantity: str) -> None:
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
        "Laptops",
        "--quantity",
        quantity,
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", number).code == 0


class TestQuotaBurn:
    def test_no_quotas_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "quota-burn"))
        assert payload["rows"] == []
        assert payload["quotas"] == 0
        assert payload["short"] == 0

    def test_an_untouched_quota_has_no_burn(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli)
        row = _json(cli("report", "quota-burn"))["rows"][0]
        assert row["used"] == "0.000"
        assert row["per_day"] == "0.000"
        assert row["days_to_exhaustion"] is None
        assert row["outlasts_the_period"] is True

    def test_a_quota_that_is_being_used_has_a_rate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli)
        _declare(cli, "DECL-B1", "100")
        row = _json(cli("report", "quota-burn"))["rows"][0]
        assert row["used"] == "100.000"
        assert row["remaining"] == "900.000"
        assert row["days_to_exhaustion"] is not None

    def test_an_exhausted_quota_reads_as_exhausted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, limit="50")
        _declare(cli, "DECL-B1", "50")
        payload = _json(cli("report", "quota-burn"))
        row = payload["rows"][0]
        assert row["exhausted"] is True
        assert row["remaining"] == "0.000"
        assert payload["exhausted"] == 1

    def test_short_only_keeps_the_ones_that_will_run_dry(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, limit="60")
        _declare(cli, "DECL-B1", "50")
        full = _json(cli("report", "quota-burn"))
        short = _json(cli("report", "quota-burn", "--short-only"))
        assert len(full["rows"]) == 1
        assert short["short"] <= full["short"]

    def test_the_days_open_and_left_are_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli)
        row = _json(cli("report", "quota-burn"))["rows"][0]
        assert row["days_open"] >= 1
        assert row["days_left"] >= 0
        assert row["period_end"] == "2026-12-31"

    def test_the_heading_code_is_named(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _quota(cli)
        row = _json(cli("report", "quota-burn"))["rows"][0]
        assert row["heading"] == "8471.30"
