"""One preference rule for every door a line can come through.

A program that names a certificate cannot be claimed without one, and a certificate recorded
against no program is the same mistake seen from behind. The rule lived in the command that sets a
claim and was missed by the command that adds a line with the claim in hand, and by the CSV import
that reads one from a file.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from tests.conftest import CliResult

RESTRICTED = "2202.10"


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _program(cli: Callable[..., CliResult], code: str = "PREF-9", *, certificate: bool = True) -> None:
    options = [
        "--code",
        code,
        "--name",
        "Agreement nine",
        "--agreement",
        "AGR-9",
        "--reduced-rate",
        "2%",
        "--origins",
        "DE",
        "--valid-from",
        "2026-01-01",
        "--valid-to",
        "2026-12-31",
    ]
    if not certificate:
        options.append("--no-certificate")
    added = cli("program", "add", *options)
    assert added.code == 0, added.text


def _draft(cli: Callable[..., CliResult], number: str = "DECL-P") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _add_line(cli: Callable[..., CliResult], *extra: str) -> CliResult:
    return cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-P",
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        "DE",
        *extra,
    )


class TestTheSameRuleOnEveryDoor:
    def test_a_line_added_claiming_a_program_with_no_certificate_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _draft(cli)
        assert _add_line(cli, "--program", "PREF-9").code != 0

    def test_a_line_added_with_the_certificate_is_accepted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _draft(cli)
        added = _add_line(cli, "--program", "PREF-9", "--certificate", "CERT-9")
        assert added.code == 0, added.text
        shown = _json(cli("declaration", "show", "--declaration", "DECL-P"))["rows"][0]
        assert shown["lines"][0]["certificate_ref"] == "CERT-9"

    def test_a_line_added_with_a_certificate_and_no_program_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _add_line(cli, "--certificate", "CERT-9").code != 0

    def test_a_program_that_takes_no_certificate_refuses_one(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli, certificate=False)
        _draft(cli)
        assert _add_line(cli, "--program", "PREF-9", "--certificate", "CERT-9").code != 0

    def test_a_program_that_takes_no_certificate_needs_none(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli, certificate=False)
        _draft(cli)
        added = _add_line(cli, "--program", "PREF-9")
        assert added.code == 0, added.text

    def test_the_dedicated_command_refuses_the_same_claim(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _draft(cli)
        added = _add_line(cli)
        assert added.code == 0, added.text
        shown = _json(cli("declaration", "show", "--declaration", "DECL-P"))["rows"][0]
        assert (
            cli(
                "declaration",
                "set-line-preference",
                "--declaration",
                "DECL-P",
                "--line",
                str(shown["lines"][0]["id"]),
                "--program",
                "PREF-9",
            ).code
            != 0
        )

    def test_the_import_refuses_the_same_claim(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _program(cli)
        _draft(cli)
        path = tmp_path / "lines.csv"
        path.write_text(
            "heading,description,quantity,unit_price,origin,program\n8471.30,Laptops,1,100,DE,PREF-9\n",
            encoding="utf-8",
        )
        imported = cli("data", "import-lines", "--declaration", "DECL-P", str(path))
        assert imported.code != 0
        shown = _json(cli("declaration", "show", "--declaration", "DECL-P"))["rows"][0]
        assert shown["lines"] == []

    def test_the_import_accepts_the_claim_with_its_certificate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _program(cli)
        _draft(cli)
        path = tmp_path / "lines.csv"
        path.write_text(
            "heading,description,quantity,unit_price,origin,program,certificate\n"
            "8471.30,Laptops,1,100,DE,PREF-9,CERT-9\n",
            encoding="utf-8",
        )
        imported = cli("data", "import-lines", "--declaration", "DECL-P", str(path))
        assert imported.code == 0, imported.text
        shown = _json(cli("declaration", "show", "--declaration", "DECL-P"))["rows"][0]
        assert shown["lines"][0]["certificate_ref"] == "CERT-9"
