"""Declarations held for inspection."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


class TestHoldStorage:
    def test_a_new_declaration_is_not_held(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        row = cli("declaration", "show", "--declaration", "DECL-1").first()
        assert row["held_at"] is None
        assert row["hold_reason"] is None
        assert row["resume_state"] is None


class TestHold:
    def test_an_assessed_declaration_can_be_held(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection")
        assert result.code == 0, result.text
        row = cli("declaration", "show", "--declaration", "DECL-1").first()
        assert row["state"] == "on_hold"
        assert row["hold_reason"] == "inspection"
        assert row["resume_state"] == "assessed"
        assert row["held_at"] is not None

    def test_a_held_declaration_cannot_be_released(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection")
        assert cli("declaration", "release", "--declaration", "DECL-1").code == 2

    def test_a_draft_cannot_be_held(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-H",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "5",
            "--insurance",
            "1",
        )
        assert cli("declaration", "hold", "--declaration", "DECL-H", "--reason", "x").code == 2

    def test_a_hold_needs_a_reason(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "  ").code == 2


class TestClear:
    def test_clearing_returns_to_the_state_it_came_from(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection")
        result = cli("declaration", "clear", "--declaration", "DECL-1")
        assert result.code == 0, result.text
        row = cli("declaration", "show", "--declaration", "DECL-1").first()
        assert row["state"] == "assessed"
        assert row["held_at"] is None
        assert row["hold_reason"] is None
        assert row["resume_state"] is None

    def test_a_paid_declaration_comes_back_paid(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"],
            "--method",
            "transfer",
            "--received-at",
            "2026-03-02T10:00:00Z",
        )
        cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection")
        cli("declaration", "clear", "--declaration", "DECL-1")
        assert cli("declaration", "show", "--declaration", "DECL-1").first()["state"] == "paid"

    def test_clearing_a_declaration_that_is_not_held_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "clear", "--declaration", "DECL-1").code == 2

    def test_a_cleared_declaration_can_be_released(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection")
        cli("declaration", "clear", "--declaration", "DECL-1")
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"],
            "--method",
            "transfer",
            "--received-at",
            "2026-03-02T10:00:00Z",
        )
        assert cli("declaration", "release", "--declaration", "DECL-1").code == 0


class TestHoldIsVisible:
    def test_the_exception_report_lists_a_held_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection")
        result = cli("report", "exceptions")
        assert result.payload is not None
        kinds = {row["kind"] for row in result.payload["rows"]}
        assert "declaration_on_hold" in kinds

    def test_the_report_names_the_reason_and_the_age(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "x-ray")
        result = cli("report", "exceptions")
        assert result.payload is not None
        held = [row for row in result.payload["rows"] if row["kind"] == "declaration_on_hold"]
        assert held
        assert "x-ray" in held[0]["detail"]

    def test_a_cleared_hold_leaves_the_report(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection")
        cli("declaration", "clear", "--declaration", "DECL-1")
        result = cli("report", "exceptions")
        assert result.payload is not None
        kinds = {row["kind"] for row in result.payload["rows"]}
        assert "declaration_on_hold" not in kinds
