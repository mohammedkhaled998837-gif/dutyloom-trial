"""``report compliance-pack``: one consignment's checks in a single answer."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _line(
    cli: Callable[..., CliResult],
    number: str,
    *,
    price: str = "100",
    origin: str = "DE",
    heading: str = "8471.30",
    description: str = "Laptop computer",
    lodge: bool = False,
) -> None:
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
        description,
        "--quantity",
        "1",
        "--unit-price",
        price,
        "--origin",
        origin,
    )
    assert added.code == 0, added.text
    if lodge:
        lodged = cli("declaration", "lodge", "--declaration", number)
        assert lodged.code == 0, lodged.text


def _history(cli: Callable[..., CliResult]) -> None:
    """Two lodged lines, so price, heading and origin all have a history to compare with."""
    _line(cli, "DECL-H1", lodge=True)
    _line(cli, "DECL-H2", lodge=True)


class TestPack:
    def test_a_clean_consignment_is_clear(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D")
        payload = _json(cli("report", "compliance-pack", "--shipment", "SHP-1"))
        assert payload["clear"] is True
        assert payload["flagged"] == 0

    def test_the_drafts_on_the_shipment_are_named(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D")
        payload = _json(cli("report", "compliance-pack", "--shipment", "SHP-1"))
        assert "DECL-D" in payload["drafts"]

    def test_a_cheap_line_shows_up_in_the_price_check(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D", price="10")
        payload = _json(cli("report", "compliance-pack", "--shipment", "SHP-1"))
        assert payload["clear"] is False
        assert payload["price"][0]["declaration"] == "DECL-D"

    def test_an_unusual_origin_shows_up_in_the_origin_check(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D", origin="CN")
        payload = _json(cli("report", "compliance-pack", "--shipment", "SHP-1"))
        assert payload["origin"][0]["declaration"] == "DECL-D"

    def test_an_unready_draft_is_named(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-E", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        payload = _json(cli("report", "compliance-pack", "--shipment", "SHP-1"))
        assert payload["unready"] == ["DECL-E"]
        assert payload["clear"] is False

    def test_a_shipment_with_no_drafts_is_not_flagged(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "compliance-pack", "--shipment", "SHP-1"))
        assert payload["drafts"] == []
        assert payload["flagged"] == 0

    def test_another_shipments_drafts_stay_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        other = cli(
            "shipment",
            "add",
            "--reference",
            "SHP-2",
            "--trader",
            "ACME",
            "--mode",
            "sea",
            "--port",
            "EGALY",
            "--arrival",
            "2026-12-31T10:00:00+02:00",
        )
        assert other.code == 0, other.text
        _history(cli)
        created = cli(
            "declaration", "create", "--number", "DECL-O", "--shipment", "SHP-2", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        payload = _json(cli("report", "compliance-pack", "--shipment", "SHP-1"))
        assert "DECL-O" not in payload["drafts"]


class TestRefusals:
    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "compliance-pack", "--shipment", "NOPE").code != 0

    def test_a_threshold_outside_the_range_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "compliance-pack", "--shipment", "SHP-1", "--threshold", "0").code != 0

    def test_a_minimum_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "compliance-pack", "--shipment", "SHP-1", "--min-samples", "0").code != 0
