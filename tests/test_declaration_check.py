"""``declaration check``: every question lodgement asks, answered at once."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-C") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _line(
    cli: Callable[..., CliResult], number: str, *, heading: str = "8471.30", licence: str | None = None
) -> None:
    args = [
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        heading,
        "--description",
        "Goods",
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        "DE",
    ]
    if licence is not None:
        args += ["--licence", licence]
    added = cli(*args)
    assert added.code == 0, added.text


def _checks(payload: dict[str, object]) -> dict[str, dict[str, object]]:
    return {str(row["name"]): row for row in payload["checks"]}


class TestDeclarationCheck:
    def test_an_empty_draft_is_not_ready(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        result = cli("declaration", "check", "--declaration", "DECL-C")
        assert result.code == 1
        assert result.payload is not None
        assert result.payload["ready"] is False
        assert "has_lines" in result.payload["failed"]

    def test_a_complete_draft_is_ready(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        _line(cli, "DECL-C")
        payload = _json(cli("declaration", "check", "--declaration", "DECL-C"))
        assert payload["ready"] is True
        assert payload["failed"] == []
        assert _checks(payload)["has_lines"]["detail"] == "1 line(s) on the declaration"
        assert _checks(payload)["trader_active"]["ok"] is True

    def test_the_charge_is_reported_as_a_check(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli, "DECL-C")
        payload = _json(cli("declaration", "check", "--declaration", "DECL-C"))
        detail = str(_checks(payload)["prices"]["detail"])
        assert detail.startswith("the charge would be $")

    def test_a_restricted_line_with_no_licence_fails(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli, "DECL-C", heading="2202.10")
        result = cli("declaration", "check", "--declaration", "DECL-C")
        assert result.code == 1
        assert result.payload is not None
        assert result.payload["failed"] == ["licence_line_1"]
        assert "restricted" in str(_checks(result.payload)["licence_line_1"]["detail"])

    def test_a_licence_the_trader_holds_passes(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli, "DECL-C", heading="2202.10", licence="LIC-9")
        payload = _json(cli("declaration", "check", "--declaration", "DECL-C"))
        assert payload["ready"] is True
        assert _checks(payload)["licence_line_1"]["ok"] is True

    def test_a_licence_for_another_heading_never_reaches_the_line(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        # The reference is checked at the door it comes in by, so a line that names a licence the
        # trader does not hold for this heading is refused before it can be checked for lodgement.
        _draft(cli)
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-C",
            "--heading",
            "2202.10",
            "--description",
            "Goods",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
            "--licence",
            "LIC-OTHER",
        )
        assert added.code != 0

    def test_a_trader_on_hold_fails_the_first_check(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli, "DECL-C")
        assert cli("trader", "hold", "ACME", "--reason", "unpaid fees").code == 0
        result = cli("declaration", "check", "--declaration", "DECL-C")
        assert result.code == 1
        assert result.payload["failed"] == ["trader_active"]

    def test_a_lodged_declaration_is_not_checked_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "check", "--declaration", "DECL-1").code != 0
