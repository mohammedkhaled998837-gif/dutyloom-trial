"""Licence gaps: the restricted headings a trader cannot lodge today."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _rows(payload: dict[str, object]) -> list[dict[str, object]]:
    return payload["rows"]  # type: ignore[return-value]


class TestLicenceGaps:
    def test_the_seeded_licence_covers_the_restricted_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "licence-gaps"))
        assert payload["gaps"] == 0
        assert payload["traders"][0]["covered"] == 1
        assert payload["traders"][0]["gaps"] == 0

    def test_a_second_trader_with_no_licence_has_a_gap(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli("trader", "add", "--code", "BETA", "--name", "Beta Imports")
        assert added.code == 0, added.text
        payload = _json(cli("report", "licence-gaps"))
        assert payload["gaps"] == 1
        row = _rows(payload)[0]
        assert row["trader"] == "BETA"
        assert row["heading"] == "2202.10"
        assert row["authority"] == "FOOD-AUTH"
        assert row["reason"] == "no licence held"

    def test_an_expired_licence_is_named_as_expired(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli("trader", "add", "--code", "BETA", "--name", "Beta Imports")
        assert added.code == 0, added.text
        licence = cli(
            "licence",
            "add",
            "--trader",
            "BETA",
            "--heading",
            "2202.10",
            "--authority",
            "FOOD-AUTH",
            "--reference",
            "LIC-OLD",
            "--from",
            "2025-01-01",
            "--to",
            "2025-12-31",
        )
        assert licence.code == 0, licence.text
        row = _rows(_json(cli("report", "licence-gaps")))[0]
        assert "expired on 2025-12-31" in str(row["reason"])

    def test_a_licence_that_starts_later_is_named_as_pending(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli("trader", "add", "--code", "BETA", "--name", "Beta Imports")
        assert added.code == 0, added.text
        licence = cli(
            "licence",
            "add",
            "--trader",
            "BETA",
            "--heading",
            "2202.10",
            "--authority",
            "FOOD-AUTH",
            "--reference",
            "LIC-NEXT",
            "--from",
            "2027-01-01",
            "--to",
            "2027-12-31",
        )
        assert licence.code == 0, licence.text
        row = _rows(_json(cli("report", "licence-gaps")))[0]
        assert "starts on 2027-01-01" in str(row["reason"])

    def test_a_covering_licence_closes_the_gap(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli("trader", "add", "--code", "BETA", "--name", "Beta Imports")
        assert added.code == 0, added.text
        assert _json(cli("report", "licence-gaps"))["gaps"] == 1
        licence = cli(
            "licence",
            "add",
            "--trader",
            "BETA",
            "--heading",
            "2202.10",
            "--authority",
            "FOOD-AUTH",
            "--reference",
            "LIC-NEW",
            "--from",
            "2026-01-01",
            "--to",
            "2027-12-31",
        )
        assert licence.code == 0, licence.text
        payload = _json(cli("report", "licence-gaps"))
        assert payload["gaps"] == 0
        assert payload["traders"][1]["covered"] == 1

    def test_the_traders_are_ranked_by_their_gaps(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        for code in ("BETA", "GAMMA"):
            added = cli("trader", "add", "--code", code, "--name", f"{code} Imports")
            assert added.code == 0, added.text
        payload = _json(cli("report", "licence-gaps"))
        assert [row["trader"] for row in payload["traders"]] == ["BETA", "GAMMA", "ACME"]
