"""Checking whether an assessment still rests on today's schedule."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


class TestDrift:
    def test_a_freshly_assessed_declaration_has_not_drifted(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("report", "drift", "--declaration", "DECL-1")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["clean"] is True
        assert result.payload["drifted"] == 0

    def test_a_corrected_rate_shows_as_drift(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        # The schedule is corrected after the declaration was assessed.
        assert cli("tariff", "set-duty", "8471.30", "--ad-valorem", "12%").code == 0
        result = cli("report", "drift", "--declaration", "DECL-1")
        assert result.code == 1
        assert result.payload is not None
        assert result.payload["drifted"] >= 1
        kinds = {row["kind"] for row in result.payload["rows"]}
        assert "rate_changed" in kinds

    def test_the_stored_duty_is_never_recomputed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        before = cli("declaration", "show", "--declaration", "DECL-1").first()["assessments"][0]["total"]
        cli("tariff", "set-duty", "8471.30", "--ad-valorem", "20%")
        cli("report", "drift", "--declaration", "DECL-1")
        after = cli("declaration", "show", "--declaration", "DECL-1").first()["assessments"][0]["total"]
        assert before == after

    def test_a_declaration_without_an_assessment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-N",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "10",
            "--insurance",
            "1",
        )
        assert cli("report", "drift", "--declaration", "DECL-N").code == 2

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "drift", "--declaration", "NOPE").code == 2
