"""Duty by origin: which countries the money came from, and how much of it was preferred."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _declaration(cli: Callable[..., CliResult], number: str, origin: str, *, program: bool = False) -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    args = [
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        origin,
    ]
    if program:
        args += ["--program", "P-1", "--certificate", "CERT-1"]
    added = cli(*args)
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", number).code == 0
    assert cli("declaration", "assess", "--declaration", number).code == 0


def _program(cli: Callable[..., CliResult]) -> None:
    added = cli(
        "program",
        "add",
        "--code",
        "P-1",
        "--name",
        "Program one",
        "--agreement",
        "A-1",
        "--reduced-rate",
        "0%",
        "--origins",
        "DE",
        "--valid-from",
        "2026-01-01",
        "--valid-to",
        "2026-12-31",
    )
    assert added.code == 0, added.text


class TestDutyByOrigin:
    def test_no_assessments_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "duty-by-origin"))
        assert payload["rows"] == []
        assert payload["duty_total"] == "$0.00"
        assert payload["origins"] == 0

    def test_one_origin_is_counted(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _declaration(cli, "DECL-O1", "DE")
        payload = _json(cli("report", "duty-by-origin"))
        row = payload["rows"][0]
        assert row["origin"] == "DE"
        assert row["declarations"] == 1
        assert row["lines"] == 1
        assert row["preferred_lines"] == 0
        assert row["preferred_share"] == "0.00%"
        assert payload["duty_total"] == row["duty"]

    def test_origins_are_ranked_by_duty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _declaration(cli, "DECL-O1", "DE")
        _declaration(cli, "DECL-O2", "DE")
        _declaration(cli, "DECL-O3", "FR")
        payload = _json(cli("report", "duty-by-origin"))
        origins = [row["origin"] for row in payload["rows"]]
        assert origins == ["DE", "FR"]
        assert payload["rows"][0]["declarations"] == 2

    def test_a_preferred_line_shows_in_the_share(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _declaration(cli, "DECL-O1", "DE", program=True)
        payload = _json(cli("report", "duty-by-origin"))
        row = payload["rows"][0]
        assert row["preferred_lines"] == 1
        assert row["preferred_share"] == "100.00%"
        assert payload["preferred_lines"] == 1

    def test_the_window_narrows_the_report(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declaration(cli, "DECL-O1", "DE")
        payload = _json(cli("report", "duty-by-origin", "--since", "2030-01-01T00:00:00Z"))
        assert payload["rows"] == []

    def test_a_voided_declaration_is_left_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declaration(cli, "DECL-O1", "DE")
        voided = cli("declaration", "void", "--declaration", "DECL-O1", "--reason", "lodged in error")
        assert voided.code == 0, voided.text
        payload = _json(cli("report", "duty-by-origin"))
        assert payload["rows"] == []
