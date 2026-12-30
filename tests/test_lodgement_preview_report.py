"""``report lodgement-preview``: one consignment's charge, before it is lodged."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _cents(rendered: object) -> int:
    """A rendered amount back to cents, so two figures can be compared exactly."""
    text = str(rendered).replace("$", "").replace(",", "")
    whole, _, part = text.partition(".")
    return int(whole) * 100 + int((part or "0").ljust(2, "0")[:2])


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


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


class TestConsignmentPreview:
    def test_every_draft_on_the_shipment_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        _draft(cli, "DECL-B")
        payload = _json(cli("report", "lodgement-preview", "--shipment", "SHP-1"))
        assert payload["drafts"] == 2
        assert sorted(row["declaration"] for row in payload["rows"]) == ["DECL-A", "DECL-B"]

    def test_the_charge_is_the_sum_of_the_drafts(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        _draft(cli, "DECL-B")
        payload = _json(cli("report", "lodgement-preview", "--shipment", "SHP-1"))
        rows = payload["rows"]
        assert _cents(payload["charge"]) == sum(_cents(row["charge"]) for row in rows)

    def test_each_row_charges_what_its_own_preview_charges(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        payload = _json(cli("report", "lodgement-preview", "--shipment", "SHP-1"))
        single = _json(cli("declaration", "lodge", "--declaration", "DECL-A", "--dry-run"))
        assert payload["rows"][0]["charge"] == single["charge"]["totals"]["total"]

    def test_a_ready_consignment_says_it_would_lodge(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        assert _json(cli("report", "lodgement-preview", "--shipment", "SHP-1"))["would_lodge"] is True

    def test_nothing_is_lodged(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "DECL-A")
        _json(cli("report", "lodgement-preview", "--shipment", "SHP-1"))
        shown = _json(cli("declaration", "show", "--declaration", "DECL-A"))["rows"][0]
        assert shown["state"] == "draft"

    def test_a_short_quota_is_named(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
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
            "1",
            "--rate",
            "0%",
        )
        assert opened.code == 0, opened.text
        _draft(cli, "DECL-A", quantity="5")
        payload = _json(cli("report", "lodgement-preview", "--shipment", "SHP-1"))
        assert payload["short_headings"] == ["8471.30"]
        # Short is a warning: the lodge goes through and the excess is charged outside the quota.
        assert payload["would_lodge"] is True

    def test_a_shipment_with_no_drafts_lodges_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "lodgement-preview", "--shipment", "SHP-1"))
        assert payload["drafts"] == 0
        assert payload["would_lodge"] is False

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "lodgement-preview", "--shipment", "NOPE").code != 0
