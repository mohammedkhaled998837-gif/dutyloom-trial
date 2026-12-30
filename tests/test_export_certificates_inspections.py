"""``data export-certificates`` and ``data export-inspections``: the paper an audit asks for."""

from __future__ import annotations

import csv
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _program(cli: Callable[..., CliResult]) -> None:
    added = cli(
        "program",
        "add",
        "--code",
        "EU-DE",
        "--name",
        "European partnership",
        "--agreement",
        "Association agreement",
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


def _claimed(cli: Callable[..., CliResult], number: str = "DECL-C1") -> None:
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
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    shown = _json(cli("declaration", "show", "--declaration", number))["rows"][0]
    claimed = cli(
        "declaration",
        "set-line-preference",
        "--declaration",
        number,
        "--line",
        str(shown["lines"][0]["id"]),
        "--program",
        "EU-DE",
        "--certificate",
        "CERT-9",
    )
    assert claimed.code == 0, claimed.text
    lodged = cli("declaration", "lodge", "--declaration", number)
    assert lodged.code == 0, lodged.text


class TestCertificateExport:
    def test_the_file_holds_one_row_per_certificate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _program(cli)
        _claimed(cli)
        path = tmp_path / "certificates.csv"
        payload = _json(cli("data", "export-certificates", str(path)))
        assert payload["rows"][0]["rows"] == 1
        rows = _rows(path)
        assert rows[0]["certificate"] == "CERT-9"
        assert rows[0]["trader_code"] == "ACME"
        assert rows[0]["programs"] == "EU-DE"

    def test_the_columns_are_the_register(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _program(cli)
        _claimed(cli)
        path = tmp_path / "certificates.csv"
        _json(cli("data", "export-certificates", str(path)))
        assert list(_rows(path)[0]) == [
            "certificate",
            "trader_code",
            "programs",
            "mixed_programs",
            "headings",
            "declarations",
            "lines",
            "duty",
            "customs_value",
            "first_used",
            "last_used",
        ]

    def test_an_empty_book_writes_the_header_only(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "certificates.csv"
        payload = _json(cli("data", "export-certificates", str(path)))
        assert payload["rows"][0]["rows"] == 0
        assert _rows(path) == []


class TestInspectionExport:
    def test_the_file_holds_one_row_per_episode(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        held = cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "value queried")
        assert held.code == 0, held.text
        path = tmp_path / "inspections.csv"
        payload = _json(cli("data", "export-inspections", str(path)))
        assert payload["rows"][0]["rows"] == 1
        rows = _rows(path)
        assert rows[0]["declaration"] == "DECL-1"
        assert rows[0]["reason"] == "value queried"
        assert rows[0]["open"] == "yes"

    def test_a_closed_episode_carries_its_end(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "x").code == 0
        assert cli("declaration", "clear", "--declaration", "DECL-1").code == 0
        path = tmp_path / "inspections.csv"
        _json(cli("data", "export-inspections", str(path)))
        row = _rows(path)[0]
        assert row["open"] == "no"
        assert row["released_at"] != ""

    def test_an_unheld_book_writes_the_header_only(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "inspections.csv"
        payload = _json(cli("data", "export-inspections", str(path)))
        assert payload["rows"][0]["rows"] == 0
        assert _rows(path) == []


class TestRefusals:
    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "certificates.csv"
        assert cli("data", "export-certificates", str(path), "--limit", "0").code != 0

    def test_an_unparseable_instant_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "inspections.csv"
        assert cli("data", "export-inspections", str(path), "--since", "yesterday").code != 0
