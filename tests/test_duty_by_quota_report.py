"""Duty cleared under each tariff quota.

A quota is a ceiling on a reduced rate, so the duty under it is what the rate saved
and the quantity beside it is what that saving cost in room.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quota(cli: Callable[..., CliResult], *, limit: str = "1000") -> str:
    payload = _json(
        cli(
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
            "0%",
        )
    )
    return str(payload["quota"])


def _declare(cli: Callable[..., CliResult], number: str, quantity: str = "10") -> None:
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
        "900",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", number).code == 0


class TestReport:
    def test_an_empty_ledger_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "duty-by-quota"))
        assert payload["rows"] == []
        assert payload["quotas"] == 0
        assert payload["duty_total"] == "$0.00"

    def test_a_quota_line_reads_under_its_quota(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        _declare(cli, "DECL-1")
        payload = _json(cli("report", "duty-by-quota"))
        assert payload["quotas"] == 1
        row = payload["rows"][0]
        assert row["quota_id"] == quota_id
        assert row["heading"] == "8471.30"
        assert row["declarations"] == 1

    def test_the_quantity_on_the_line_is_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli)
        _declare(cli, "DECL-1", quantity="10")
        payload = _json(cli("report", "duty-by-quota"))
        assert payload["quantity_total"] == "10"

    def test_the_quota_rate_shows_in_the_duty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli)
        _declare(cli, "DECL-1")
        payload = _json(cli("report", "duty-by-quota"))
        assert payload["rows"][0]["duty"] == "$0.00"
        assert payload["rows"][0]["duty_per_unit"] == "$0.00"

    def test_a_line_without_a_quota_stays_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1")
        payload = _json(cli("report", "duty-by-quota"))
        assert payload["quotas"] == 0

    def test_the_window_narrows_the_report(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli)
        _declare(cli, "DECL-1")
        payload = _json(
            cli(
                "report",
                "duty-by-quota",
                "--since",
                "2020-01-01T00:00:00Z",
                "--until",
                "2020-12-31T00:00:00Z",
            )
        )
        assert payload["rows"] == []
