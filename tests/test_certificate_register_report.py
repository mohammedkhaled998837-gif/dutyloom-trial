"""``report certificate-register``: what each preference certificate carried."""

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
    code: str = "EU-DE",
    rate: str = "0%",
    *,
    certificate: bool = True,
) -> None:
    options = [
        "--code",
        code,
        "--name",
        "European partnership",
        "--agreement",
        "Association agreement",
        "--reduced-rate",
        rate,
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


def _claimed_declaration(
    cli: Callable[..., CliResult],
    number: str,
    *,
    program: str = "EU-DE",
    certificate: str | None = "CERT-1",
) -> None:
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
        "Laptop computer",
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    shown = _json(cli("declaration", "show", "--declaration", number))["rows"][0]
    line_id = str(shown["lines"][0]["id"])
    options = ["--declaration", number, "--line", line_id, "--program", program]
    if certificate is not None:
        options += ["--certificate", certificate]
    claimed = cli("declaration", "set-line-preference", *options)
    assert claimed.code == 0, claimed.text
    lodged = cli("declaration", "lodge", "--declaration", number)
    assert lodged.code == 0, lodged.text


class TestRegister:
    def test_a_claim_with_a_certificate_is_registered(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _claimed_declaration(cli, "DECL-P1")
        payload = _json(cli("report", "certificate-register"))
        assert payload["certificates"] == 1
        row = payload["rows"][0]
        assert row["certificate"] == "CERT-1"
        assert row["programs"] == ["EU-DE"]
        assert row["trader"] == "ACME"

    def test_the_lines_and_declarations_on_it_are_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _claimed_declaration(cli, "DECL-P1")
        _claimed_declaration(cli, "DECL-P2")
        row = _json(cli("report", "certificate-register"))["rows"][0]
        assert row["lines"] == 2
        assert row["declarations"] == ["DECL-P1", "DECL-P2"]

    def test_the_duty_the_claim_carried_is_totalled(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _claimed_declaration(cli, "DECL-P1")
        payload = _json(cli("report", "certificate-register"))
        assert payload["duty_covered"] == payload["rows"][0]["duty"]

    def test_a_program_that_needs_no_certificate_is_not_a_gap(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli, certificate=False)
        _claimed_declaration(cli, "DECL-P1", certificate=None)
        payload = _json(cli("report", "certificate-register"))
        assert payload["certificates"] == 0
        assert payload["uncertified"] == 0

    def test_a_claim_that_owes_paper_and_has_none_is_refused_at_the_source(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        created = cli(
            "declaration", "create", "--number", "DECL-P1", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-P1",
            "--heading",
            "8471.30",
            "--description",
            "Laptop computer",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        assert added.code == 0, added.text
        shown = _json(cli("declaration", "show", "--declaration", "DECL-P1"))["rows"][0]
        claimed = cli(
            "declaration",
            "set-line-preference",
            "--declaration",
            "DECL-P1",
            "--line",
            str(shown["lines"][0]["id"]),
            "--program",
            "EU-DE",
        )
        assert claimed.code != 0

    def test_a_line_with_no_claim_is_not_in_the_register(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "certificate-register"))
        assert payload["certificates"] == 0
        assert payload["uncertified"] == 0

    def test_two_certificates_are_listed_by_what_they_carried(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _claimed_declaration(cli, "DECL-P1", certificate="CERT-1")
        _claimed_declaration(cli, "DECL-P2", certificate="CERT-2")
        payload = _json(cli("report", "certificate-register"))
        assert payload["certificates"] == 2
        assert [row["certificate"] for row in payload["rows"]] == ["CERT-1", "CERT-2"]

    def test_the_trader_filter_narrows_the_read(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _claimed_declaration(cli, "DECL-P1")
        assert _json(cli("report", "certificate-register", "--trader", "ACME"))["certificates"] == 1


class TestRefusals:
    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "certificate-register", "--limit", "0").code != 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "certificate-register", "--trader", "NOPE").code != 0

    def test_an_unparseable_instant_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "certificate-register", "--since", "yesterday").code != 0
