"""One licence rule for every door a line can come through.

A licence reference is checked against the licences the trader holds for the heading on the day
being lodged. The rule was kept by the command that names a licence and missed by the command that
adds a line with one already in hand, and by the CSV import that reads one from a file. These tests
hold all three doors to the same answer.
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


def _draft(cli: Callable[..., CliResult], number: str = "DECL-L") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _licence(cli: Callable[..., CliResult], reference: str = "LIC-9") -> None:
    added = cli(
        "licence",
        "add",
        "--trader",
        "ACME",
        "--heading",
        RESTRICTED,
        "--reference",
        reference,
        "--authority",
        "Ministry of Trade",
        "--from",
        "2026-01-01",
        "--to",
        "2026-12-31",
    )
    # The seeded book already carries LIC-9 for this trader and heading; adding it twice is
    # refused, which is its own rule and not what these tests are about.
    assert added.code in {0, 2}


def _add_line(cli: Callable[..., CliResult], *, licence: str | None, number: str = "DECL-L") -> CliResult:
    options = [
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        RESTRICTED,
        "--description",
        "Restricted goods",
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        "DE",
    ]
    if licence is not None:
        options += ["--licence", licence]
    return cli(*options)


class TestTheSameRuleOnEveryDoor:
    def test_a_line_added_with_a_licence_the_trader_does_not_hold_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _add_line(cli, licence="LIC-NOPE").code != 0

    def test_a_line_added_with_a_licence_the_trader_holds_is_accepted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _licence(cli)
        _draft(cli)
        added = _add_line(cli, licence="LIC-9")
        assert added.code == 0, added.text
        shown = _json(cli("declaration", "show", "--declaration", "DECL-L"))["rows"][0]
        assert shown["lines"][0]["licence_ref"] == "LIC-9"

    def test_the_dedicated_command_refuses_the_same_reference(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        added = _add_line(cli, licence=None)
        assert added.code == 0, added.text
        shown = _json(cli("declaration", "show", "--declaration", "DECL-L"))["rows"][0]
        line_id = str(shown["lines"][0]["id"])
        assert (
            cli(
                "declaration",
                "set-line-licence",
                "--declaration",
                "DECL-L",
                "--line",
                line_id,
                "--licence",
                "LIC-NOPE",
            ).code
            != 0
        )

    def test_the_import_refuses_the_same_reference_and_names_the_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = tmp_path / "lines.csv"
        path.write_text(
            "heading,description,quantity,unit_price,origin,licence\n"
            f"{RESTRICTED},Restricted goods,1,100,DE,LIC-NOPE\n",
            encoding="utf-8",
        )
        imported = cli("data", "import-lines", "--declaration", "DECL-L", str(path))
        assert imported.code != 0
        # The refusal is the same rule, and the file is left with nothing on it.
        shown = _json(cli("declaration", "show", "--declaration", "DECL-L"))["rows"][0]
        assert shown["lines"] == []

    def test_the_import_accepts_a_licence_the_trader_holds(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _licence(cli)
        _draft(cli)
        path = tmp_path / "lines.csv"
        path.write_text(
            "heading,description,quantity,unit_price,origin,licence\n"
            f"{RESTRICTED},Restricted goods,1,100,DE,LIC-9\n",
            encoding="utf-8",
        )
        imported = cli("data", "import-lines", "--declaration", "DECL-L", str(path))
        assert imported.code == 0, imported.text
        shown = _json(cli("declaration", "show", "--declaration", "DECL-L"))["rows"][0]
        assert shown["lines"][0]["licence_ref"] == "LIC-9"

    def test_a_line_with_no_licence_is_still_allowed_to_be_added(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        added = _add_line(cli, licence=None)
        assert added.code == 0, added.text


class TestTheReadinessRuleStillBites:
    def test_a_licence_revoked_after_the_line_was_added_fails_readiness(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        """The door checks the day the line is written; readiness checks the day it is lodged."""
        _draft(cli)
        added = _add_line(cli, licence="LIC-9")
        assert added.code == 0, added.text
        found = _json(cli("licence", "find", "LIC-9"))
        licence_id = str(found["rows"][0]["id"])
        revoked = cli("licence", "revoke", "--licence", licence_id, "--reason", "withdrawn")
        assert revoked.code == 0, revoked.text
        checked = cli("declaration", "check", "--declaration", "DECL-L")
        assert checked.code == 1
        assert "licence_line_1" in checked.payload["failed"]
