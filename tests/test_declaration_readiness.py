"""Every reason a lodgement would be refused, before lodging anything.

The guards stop at the first refusal, which is right for a lodgement and wrong for
a desk preparing one: fixing the licence only to be told about the credit ceiling
costs a second round trip.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    """Readiness exits 1 when something would refuse the lodgement; both are answers."""
    assert result.code in (0, 1), result.text
    assert result.payload is not None
    return result.payload


def _checks(payload: dict[str, object]) -> dict[str, dict[str, object]]:
    return {str(row["check"]): row for row in payload["checks"]}  # type: ignore[index,union-attr]


def _draft(cli: Callable[..., CliResult], number: str = "DECL-9", heading: str = "8471.30") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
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
    )
    assert added.code == 0, added.text


class TestReadiness:
    def test_a_complete_draft_is_ready(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        payload = _json(cli("declaration", "readiness", "--declaration", "DECL-9"))
        assert payload["ready"] is True
        assert payload["failing"] == 0

    def test_an_empty_draft_says_it_has_no_lines(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-9", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        payload = _json(cli("declaration", "readiness", "--declaration", "DECL-9"))
        assert payload["ready"] is False
        assert _checks(payload)["lines"]["ok"] is False

    def test_a_restricted_line_without_a_licence_is_caught(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, heading="2202.10")
        payload = _json(cli("declaration", "readiness", "--declaration", "DECL-9"))
        assert payload["ready"] is False
        assert _checks(payload)["licence line 1"]["ok"] is False

    def test_a_restricted_line_with_a_licence_passes(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-9", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-9",
            "--heading",
            "2202.10",
            "--description",
            "Cans",
            "--quantity",
            "10",
            "--unit-price",
            "1",
            "--origin",
            "DE",
            "--licence",
            "LIC-9",
        )
        assert added.code == 0, added.text
        payload = _json(cli("declaration", "readiness", "--declaration", "DECL-9"))
        assert _checks(payload)["licence line 1"]["ok"] is True

    def test_a_trader_on_hold_is_caught(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        assert cli("trader", "hold", "ACME", "--reason", "unpaid").code == 0
        payload = _json(cli("declaration", "readiness", "--declaration", "DECL-9"))
        assert _checks(payload)["trader"]["ok"] is False

    def test_a_ceiling_already_reached_is_caught(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-9")
        assert cli("trader", "credit-limit", "ACME", "--limit", lodged["total"].lstrip("$")).code == 0
        payload = _json(cli("declaration", "readiness", "--declaration", "DECL-9"))
        assert _checks(payload)["credit"]["ok"] is False

    def test_a_cancelled_shipment_is_caught(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli(
            "shipment",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "SHP-2",
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-04-01T09:00:00Z",
        )
        assert added.code == 0, added.text
        assert cli("shipment", "cancel", "SHP-2", "--reason", "order cancelled").code == 0
        created = cli(
            "declaration", "create", "--number", "DECL-9", "--shipment", "SHP-2", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        payload = _json(cli("declaration", "readiness", "--declaration", "DECL-9"))
        assert _checks(payload)["shipment"]["ok"] is False

    def test_a_lodged_declaration_is_not_lodgable(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("declaration", "readiness", "--declaration", "DECL-1")
        assert payload.code != 0
        assert payload.payload is not None
        assert payload.payload["ready"] is False

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "readiness", "--declaration", "NOPE").code != 0
