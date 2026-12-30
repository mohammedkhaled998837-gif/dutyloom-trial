"""Duty cleared under each import licence.

A licence is what makes a restricted heading clearable at all, so the duty carried
under one is the measure of what it is worth to the trader - and of what stops if
the authority declines to renew it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _declare(cli: Callable[..., CliResult], number: str, heading: str, licence: str | None) -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    argv = [
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        heading,
        "--description",
        "Goods",
        "--quantity",
        "10",
        "--unit-price",
        "100",
        "--origin",
        "DE",
    ]
    if licence is not None:
        argv += ["--licence", licence]
    added = cli(*argv)
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", number).code == 0


class TestReport:
    def test_an_empty_ledger_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "duty-by-licence"))
        assert payload["rows"] == []
        assert payload["licences"] == 0
        assert payload["duty_total"] == "$0.00"

    def test_a_licensed_line_reads_under_its_licence(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1", "2202.10", "LIC-9")
        payload = _json(cli("report", "duty-by-licence"))
        assert payload["licences"] == 1
        row = payload["rows"][0]
        assert row["licence"] == "LIC-9"
        assert row["trader"] == "ACME"
        assert row["declarations"] == 1

    def test_the_duty_on_the_line_is_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1", "2202.10", "LIC-9")
        payload = _json(cli("report", "duty-by-licence"))
        assert payload["duty_total"] != "$0.00"
        assert payload["rows"][0]["duty"] == payload["duty_total"]

    def test_unlicensed_lines_are_kept_apart(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1", "2202.10", "LIC-9")
        _declare(cli, "DECL-2", "8471.30", None)
        payload = _json(cli("report", "duty-by-licence"))
        labels = [row["licence"] for row in payload["rows"]]
        assert "no licence" in labels
        assert payload["licences"] == 1

    def test_a_voided_declaration_leaves_the_report(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1", "2202.10", "LIC-9")
        before = _json(cli("report", "duty-by-licence"))
        assert before["licences"] == 1
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "lodged twice").code == 0
        after = _json(cli("report", "duty-by-licence"))
        assert after["licences"] == 0
        assert after["duty_total"] == "$0.00"

    def test_the_window_narrows_the_report(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1", "2202.10", "LIC-9")
        payload = _json(
            cli(
                "report",
                "duty-by-licence",
                "--since",
                "2020-01-01T00:00:00Z",
                "--until",
                "2020-12-31T00:00:00Z",
            )
        )
        assert payload["rows"] == []
