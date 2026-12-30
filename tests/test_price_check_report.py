"""``report price-check``: draft lines priced well under their heading's history."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _line(cli: Callable[..., CliResult], number: str, price: str, *, heading: str = "8471.30") -> None:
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
        "Laptop",
        "--quantity",
        "1",
        "--unit-price",
        price,
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


def _history(cli: Callable[..., CliResult], count: int = 3, price: str = "100") -> None:
    """Earlier lodgements of the same heading, so a median exists."""
    for index in range(count):
        number = f"DECL-H{index + 1}"
        _line(cli, number, price)
        lodged = cli("declaration", "lodge", "--declaration", number)
        assert lodged.code == 0, lodged.text


class TestFlagging:
    def test_a_line_far_below_the_median_is_flagged(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D", "50")
        payload = _json(cli("report", "price-check"))
        assert payload["flagged"] == 1
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-D"
        assert row["median"] == "$100.00"
        assert row["below_median_bp"] == 5000

    def test_a_line_close_to_the_median_is_left_alone(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D", "95")
        assert _json(cli("report", "price-check"))["flagged"] == 0

    def test_a_line_above_the_median_is_left_alone(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D", "300")
        assert _json(cli("report", "price-check"))["flagged"] == 0

    def test_a_heading_with_too_little_history_is_left_alone(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli, count=2)
        _line(cli, "DECL-D", "10")
        assert _json(cli("report", "price-check"))["flagged"] == 0

    def test_a_lower_minimum_brings_the_short_history_back(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli, count=2)
        _line(cli, "DECL-D", "10")
        payload = _json(cli("report", "price-check", "--min-samples", "2"))
        assert payload["flagged"] == 1

    def test_a_wider_threshold_flags_more(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D", "80")
        assert _json(cli("report", "price-check"))["flagged"] == 0
        assert _json(cli("report", "price-check", "--threshold", "10"))["flagged"] == 1

    def test_the_deepest_discount_is_listed_first(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-A", "70")
        _line(cli, "DECL-B", "20")
        rows = _json(cli("report", "price-check"))["rows"]
        assert rows[0]["declaration"] == "DECL-B"

    def test_the_heading_filter_narrows_the_read(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D", "50")
        assert _json(cli("report", "price-check", "--heading", "8471.30"))["flagged"] == 1
        assert _json(cli("report", "price-check", "--heading", "2202.10"))["flagged"] == 0

    def test_the_trader_filter_narrows_the_read(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _history(cli)
        _line(cli, "DECL-D", "50")
        assert _json(cli("report", "price-check", "--trader", "ACME"))["flagged"] == 1

    def test_a_draft_with_no_history_at_all_is_not_flagged(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-D", "1")
        assert _json(cli("report", "price-check"))["flagged"] == 0


class TestRefusals:
    def test_a_threshold_outside_the_range_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "price-check", "--threshold", "0").code != 0
        assert cli("report", "price-check", "--threshold", "100").code != 0

    def test_a_minimum_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "price-check", "--min-samples", "0").code != 0

    def test_an_unknown_heading_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "price-check", "--heading", "0000.00").code != 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "price-check", "--trader", "NOPE").code != 0
