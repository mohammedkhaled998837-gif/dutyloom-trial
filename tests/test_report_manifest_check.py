"""What was declared against what the packing list says arrived.

A heading declared and not counted, a heading counted and not declared, and a quantity that does
not match are three different phone calls, so they are three different rows.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult


def _manifest(tmp_path: Path, rows: list[str]) -> Path:
    path = tmp_path / "packing.csv"
    path.write_text("heading,quantity,description\n" + "\n".join(rows) + "\n")
    return path


def _check(cli: Callable[..., CliResult], path: Path) -> CliResult:
    return cli("report", "manifest-check", "--shipment", "SHP-1", "--file", str(path))


def _draft_with_line(cli: Callable[..., CliResult], quantity: str = "10", heading: str = "8471.30") -> None:
    assert (
        cli("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR").code
        == 0
    )
    assert (
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-1",
            "--heading",
            heading,
            "--description",
            "Goods",
            "--quantity",
            quantity,
            "--unit-price",
            "100",
            "--origin",
            "DE",
        ).code
        == 0
    )


class TestManifestCheck:
    def test_a_matching_line_is_clean(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft_with_line(cli, quantity="10")
        result = _check(cli, _manifest(tmp_path, ["8471.30,10,Laptops"]))
        assert result.code == 0
        assert result.payload is not None
        assert result.payload["clean"] is True
        assert result.payload["rows"][0]["verdict"] == "matches"

    def test_a_quantity_that_differs_is_named(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft_with_line(cli, quantity="10")
        result = _check(cli, _manifest(tmp_path, ["8471.30,8,Laptops"]))
        assert result.payload is not None
        assert result.payload["rows"][0]["verdict"] == "quantity differs"
        assert result.payload["rows"][0]["difference"] == "2"
        assert result.code != 0

    def test_a_heading_counted_and_not_declared_is_named(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft_with_line(cli)
        result = _check(cli, _manifest(tmp_path, ["8471.30,10,Laptops", "2202.10,5,Juice"]))
        assert result.payload is not None
        verdicts = {row["heading"]: row["verdict"] for row in result.payload["rows"]}
        assert verdicts["2202.10"] == "not declared"

    def test_a_heading_declared_and_not_counted_is_named(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft_with_line(cli)
        result = _check(cli, _manifest(tmp_path, ["2202.10,5,Juice"]))
        assert result.payload is not None
        verdicts = {row["heading"]: row["verdict"] for row in result.payload["rows"]}
        assert verdicts["8471.30"] == "not on the manifest"

    def test_the_same_heading_twice_on_the_list_adds_up(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft_with_line(cli, quantity="10")
        result = _check(cli, _manifest(tmp_path, ["8471.30,4,Laptops", "8471.30,6,Laptops"]))
        assert result.payload is not None
        assert result.payload["clean"] is True

    def test_an_empty_shipment_shows_every_counted_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        result = _check(cli, _manifest(tmp_path, ["8471.30,10,Laptops"]))
        assert result.payload is not None
        assert result.payload["rows"][0]["verdict"] == "not declared"


class TestRefusals:
    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _manifest(tmp_path, ["8471.30,1,Laptops"])
        assert cli("report", "manifest-check", "--shipment", "SHP-404", "--file", str(path)).code != 0

    def test_a_file_without_a_quantity_column_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "bad.csv"
        path.write_text("heading\n8471.30\n")
        assert _check(cli, path).code != 0
