"""``declaration preview``: what a draft would cost, without lodging it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-Q") -> None:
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
        "2",
        "--unit-price",
        "500",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


class TestPreview:
    def test_a_draft_is_priced(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        quote = _json(cli("declaration", "preview", "--declaration", "DECL-Q"))
        assert quote["declaration"] == "DECL-Q"
        assert quote["totals"]["duty"] != "$0.00"
        assert len(quote["lines"]) == 1

    def test_the_quote_matches_what_lodging_charges(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        quote = _json(cli("declaration", "preview", "--declaration", "DECL-Q"))
        lodged = cli("declaration", "lodge", "--declaration", "DECL-Q")
        assert lodged.code == 0, lodged.text
        assert quote["totals"] == lodged.payload["totals"]

    def test_previewing_writes_nothing(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        assert cli("declaration", "preview", "--declaration", "DECL-Q").code == 0
        shown = _json(cli("declaration", "show", "--declaration", "DECL-Q"))["rows"][0]
        assert shown["state"] == "draft"
        assert shown["assessments"] == []

    def test_an_empty_draft_cannot_be_priced(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-E", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        assert cli("declaration", "preview", "--declaration", "DECL-E").code != 0

    def test_a_lodged_declaration_is_not_quoted_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "preview", "--declaration", "DECL-1").code != 0

    def test_the_line_detail_names_the_rate_and_the_duty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        quote = _json(cli("declaration", "preview", "--declaration", "DECL-Q"))
        line = quote["lines"][0]
        assert line["description"] == "Laptops"
        assert line["duty"] != "$0.00"
        assert line["rule"] == "ad_valorem"
        assert line["rate"] > 0

    def test_a_second_preview_costs_the_same(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        first = _json(cli("declaration", "preview", "--declaration", "DECL-Q"))["totals"]
        second = _json(cli("declaration", "preview", "--declaration", "DECL-Q"))["totals"]
        assert first == second

    def test_previewing_does_not_eat_a_quota(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        opened = cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
            "--limit",
            "100",
            "--rate",
            "0%",
        )
        assert opened.code == 0, opened.text
        _draft(cli)
        before = _json(cli("report", "quota-utilization"))
        assert cli("declaration", "preview", "--declaration", "DECL-Q").code == 0
        assert cli("declaration", "preview", "--declaration", "DECL-Q").code == 0
        after = _json(cli("report", "quota-utilization"))
        assert before["rows"] == after["rows"]

    def test_a_preferred_line_is_quoted_at_the_program_rate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        program = cli(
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
        assert program.code == 0, program.text
        created = cli(
            "declaration", "create", "--number", "DECL-P", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        added = cli(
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
            "500",
            "--origin",
            "DE",
            "--program",
            "P-1",
            "--certificate",
            "CERT-1",
        )
        assert added.code == 0, added.text
        quote = _json(cli("declaration", "preview", "--declaration", "DECL-P"))
        assert quote["lines"][0]["duty"] == "$0.00"

    def test_the_total_adds_duty_tax_and_fees(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        totals = _json(cli("declaration", "preview", "--declaration", "DECL-Q"))["totals"]
        amounts = [float(str(totals[key]).lstrip("$").replace(",", "")) for key in ("duty", "tax", "fees")]
        total = float(str(totals["total"]).lstrip("$").replace(",", ""))
        assert round(sum(amounts), 2) == round(total, 2)
