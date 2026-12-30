"""``report quota-need``: quota the open drafts would need if lodged today."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quota(cli: Callable[..., CliResult], limit: str = "1000") -> None:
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
        limit,
        "--rate",
        "0%",
    )
    assert opened.code == 0, opened.text


def _draft(cli: Callable[..., CliResult], number: str, quantity: str = "2") -> None:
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
        "Laptop",
        "--quantity",
        quantity,
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


class TestNeed:
    def test_no_drafts_means_no_need(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _quota(cli)
        payload = _json(cli("report", "quota-need"))
        assert payload["quotas"] == 0
        assert payload["drafts"] == 0

    def test_a_draft_against_a_quota_is_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, "1000")
        _draft(cli, "DECL-A", quantity="2")
        payload = _json(cli("report", "quota-need"))
        row = payload["rows"][0]
        assert row["heading"] == "8471.30"
        assert row["required"] == "2"
        assert row["short"] is False

    def test_two_drafts_on_one_heading_add_up(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, "1000")
        _draft(cli, "DECL-A", quantity="2")
        _draft(cli, "DECL-B", quantity="3")
        row = _json(cli("report", "quota-need"))["rows"][0]
        assert row["required"] == "5"
        assert row["drafts"] == ["DECL-A", "DECL-B"]

    def test_a_heading_without_a_quota_is_left_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        assert _json(cli("report", "quota-need"))["quotas"] == 0

    def test_a_short_quota_names_its_shortfall(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, "4")
        _draft(cli, "DECL-A", quantity="6")
        payload = _json(cli("report", "quota-need"))
        row = payload["rows"][0]
        assert row["short"] is True
        assert row["shortfall"] == "2"
        assert payload["short_headings"] == ["8471.30"]

    def test_the_short_one_is_listed_first(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, "4")
        other = cli(
            "quota",
            "open",
            "--heading",
            "2202.10",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
            "--limit",
            "100",
            "--rate",
            "0%",
        )
        assert other.code == 0, other.text
        _draft(cli, "DECL-A", quantity="6")
        _draft(cli, "DECL-B", quantity="1")
        payload = _json(cli("report", "quota-need"))
        assert payload["rows"][0]["heading"] == "8471.30"
        assert payload["rows"][0]["short"] is True

    def test_a_lodged_declaration_is_not_a_claim_any_more(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _quota(cli, "1000")
        assert _json(cli("report", "quota-need"))["quotas"] == 0


class TestRefusals:
    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "quota-need", "--limit", "0").code != 0

    def test_an_unparseable_day_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "quota-need", "--as-of", "soon").code != 0
