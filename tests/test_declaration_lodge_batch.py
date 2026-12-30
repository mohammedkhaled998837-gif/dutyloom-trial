"""Lodging a consignment's declarations in one pass.

A vessel lands and the desk works down the shipment's drafts. The batch lodges what it can and
names what it could not, with the checks that refused it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str) -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _line(cli: Callable[..., CliResult], number: str) -> None:
    assert (
        cli(
            "declaration",
            "add-line",
            "--declaration",
            number,
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "10",
            "--unit-price",
            "900",
            "--origin",
            "DE",
        ).code
        == 0
    )


class TestBatch:
    def test_every_ready_draft_is_lodged(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "DECL-1")
        _line(cli, "DECL-1")
        _draft(cli, "DECL-2")
        _line(cli, "DECL-2")
        payload = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1"))
        assert payload["lodged"] == 2
        assert payload["left_behind"] == 0

    def test_a_lodged_draft_carries_its_charge(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        _line(cli, "DECL-1")
        row = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1"))["lodged_rows"][0]
        assert row["total"].startswith("$")

    def test_a_draft_with_no_lines_is_left_behind_with_its_reason(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        _line(cli, "DECL-1")
        _draft(cli, "DECL-2")
        result = cli("declaration", "lodge-batch", "--shipment", "SHP-1")
        assert result.payload is not None
        assert result.payload["lodged"] == 1
        assert result.payload["left_behind"] == 1
        assert "lines" in result.payload["left_rows"][0]["waiting_on"]
        assert result.code != 0

    def test_the_left_behind_draft_is_untouched(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        cli("declaration", "lodge-batch", "--shipment", "SHP-1")
        payload = _json(cli("declaration", "summary", "DECL-1"))
        assert payload["state"] == "draft"

    def test_a_dry_run_lodges_nothing(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "DECL-1")
        _line(cli, "DECL-1")
        payload = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1", "--dry-run"))
        assert payload["dry_run"] is True
        assert payload["lodged"] == 1
        assert _json(cli("declaration", "summary", "DECL-1"))["state"] == "draft"

    def test_another_shipments_drafts_are_not_touched(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "add", "--code", "BETA", "--name", "Beta Ltd").code == 0
        assert (
            cli(
                "shipment",
                "add",
                "--trader",
                "BETA",
                "--reference",
                "SHP-2",
                "--mode",
                "sea",
                "--port",
                "ALEX",
                "--arrival",
                "2026-04-01T09:00:00Z",
            ).code
            == 0
        )
        _draft(cli, "DECL-1")
        _line(cli, "DECL-1")
        assert (
            cli(
                "declaration", "create", "--number", "DECL-9", "--shipment", "SHP-2", "--currency", "EUR"
            ).code
            == 0
        )
        payload = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1"))
        assert payload["lodged"] == 1
        assert _json(cli("declaration", "summary", "DECL-9"))["state"] == "draft"


class TestRefusals:
    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "lodge-batch", "--shipment", "SHP-404").code != 0
