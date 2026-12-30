"""Claiming a preference program on a line, and naming the licence it is lodged under."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _program(
    cli: Callable[..., CliResult],
    code: str = "P-1",
    *,
    certificate: bool = True,
    origin: str = "DE",
) -> None:
    args = [
        "program",
        "add",
        "--code",
        code,
        "--name",
        f"Program {code}",
        "--agreement",
        "A-1",
        "--reduced-rate",
        "0%",
        "--origins",
        origin,
        "--valid-from",
        "2026-01-01",
        "--valid-to",
        "2026-12-31",
    ]
    if not certificate:
        args.append("--no-certificate")
    added = cli(*args)
    assert added.code == 0, added.text


def _declaration_with_line(
    cli: Callable[..., CliResult], seeded: dict[str, str], *, heading: str = "8471.30"
) -> tuple[str, str]:
    created = cli("declaration", "create", "--number", "DECL-P", "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-P",
        "--heading",
        heading,
        "--description",
        "Laptops",
        "--quantity",
        "2",
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    line_id = str(added.payload["rows"][-1]["id"])
    return "DECL-P", line_id


class TestSetLinePreference:
    def test_a_program_is_claimed_with_its_certificate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        number, line_id = _declaration_with_line(cli, seeded)
        claimed = _json(
            cli(
                "declaration",
                "set-line-preference",
                "--declaration",
                number,
                "--line",
                line_id,
                "--program",
                "P-1",
                "--certificate",
                "CERT-1",
            )
        )
        assert claimed["certificate_ref"] == "CERT-1"
        assert claimed["preference_program_id"] is not None

    def test_a_program_that_needs_a_certificate_refuses_a_bare_claim(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        number, line_id = _declaration_with_line(cli, seeded)
        result = cli(
            "declaration",
            "set-line-preference",
            "--declaration",
            number,
            "--line",
            line_id,
            "--program",
            "P-1",
        )
        assert result.code != 0

    def test_a_program_that_takes_no_certificate_refuses_one(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli, certificate=False)
        number, line_id = _declaration_with_line(cli, seeded)
        result = cli(
            "declaration",
            "set-line-preference",
            "--declaration",
            number,
            "--line",
            line_id,
            "--program",
            "P-1",
            "--certificate",
            "CERT-1",
        )
        assert result.code != 0

    def test_an_inactive_program_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        assert cli("program", "deactivate", "P-1").code == 0
        number, line_id = _declaration_with_line(cli, seeded)
        result = cli(
            "declaration",
            "set-line-preference",
            "--declaration",
            number,
            "--line",
            line_id,
            "--program",
            "P-1",
            "--certificate",
            "CERT-1",
        )
        assert result.code != 0

    def test_an_unknown_program_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        number, line_id = _declaration_with_line(cli, seeded)
        result = cli(
            "declaration",
            "set-line-preference",
            "--declaration",
            number,
            "--line",
            line_id,
            "--program",
            "NOPE",
            "--certificate",
            "CERT-1",
        )
        assert result.code != 0

    def test_the_claim_can_be_dropped(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _program(cli)
        number, line_id = _declaration_with_line(cli, seeded)
        assert (
            cli(
                "declaration",
                "set-line-preference",
                "--declaration",
                number,
                "--line",
                line_id,
                "--program",
                "P-1",
                "--certificate",
                "CERT-1",
            ).code
            == 0
        )
        dropped = _json(cli("declaration", "set-line-preference", "--declaration", number, "--line", line_id))
        assert dropped["preference_program_id"] is None
        assert dropped["certificate_ref"] is None

    def test_a_line_from_another_declaration_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _number, line_id = _declaration_with_line(cli, seeded)
        result = cli(
            "declaration",
            "set-line-preference",
            "--declaration",
            "DECL-1",
            "--line",
            line_id,
            "--program",
            "P-1",
            "--certificate",
            "CERT-1",
        )
        assert result.code != 0


class TestSetLineLicence:
    def test_a_licence_the_trader_holds_is_recorded(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        number, line_id = _declaration_with_line(cli, seeded, heading="2202.10")
        recorded = _json(
            cli(
                "declaration",
                "set-line-licence",
                "--declaration",
                number,
                "--line",
                line_id,
                "--licence",
                "LIC-9",
            )
        )
        assert recorded["licence_ref"] == "LIC-9"

    def test_a_licence_the_trader_does_not_hold_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        number, line_id = _declaration_with_line(cli, seeded, heading="2202.10")
        result = cli(
            "declaration",
            "set-line-licence",
            "--declaration",
            number,
            "--line",
            line_id,
            "--licence",
            "LIC-OTHER",
        )
        assert result.code != 0

    def test_a_licence_on_a_free_heading_is_only_a_note(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        # A licence reference on a heading that needs no licence is a remark about the file, not
        # a permission: the lodgement never looks at it, so refusing it would make a note
        # illegal. The rule polices the restricted headings, where the reference decides access.
        number, line_id = _declaration_with_line(cli, seeded, heading="8471.30")
        result = cli(
            "declaration",
            "set-line-licence",
            "--declaration",
            number,
            "--line",
            line_id,
            "--licence",
            "LIC-9",
        )
        assert result.code == 0, result.text

    def test_the_licence_can_be_cleared(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        number, line_id = _declaration_with_line(cli, seeded, heading="2202.10")
        assert (
            cli(
                "declaration",
                "set-line-licence",
                "--declaration",
                number,
                "--line",
                line_id,
                "--licence",
                "LIC-9",
            ).code
            == 0
        )
        cleared = _json(cli("declaration", "set-line-licence", "--declaration", number, "--line", line_id))
        assert cleared["licence_ref"] is None
