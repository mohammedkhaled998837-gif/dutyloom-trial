"""``report origin-check``: lines claiming an origin the goods never came from."""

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
    origin: str = "DE",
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
        "8471.30",
        "--description",
        description,
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        origin,
    )
    assert added.code == 0, added.text
    if lodge:
        lodged = cli("declaration", "lodge", "--declaration", number)
        assert lodged.code == 0, lodged.text


class TestFlagging:
    def test_a_line_from_an_unusual_origin_is_flagged(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-H1", lodge=True)
        _line(cli, "DECL-H2", lodge=True)
        _line(cli, "DECL-D", origin="CN")
        payload = _json(cli("report", "origin-check"))
        assert payload["flagged"] == 1
        row = payload["rows"][0]
        assert row["origin"] == "CN"
        assert row["expected_origin"] == "DE"
        assert row["samples"] == 2

    def test_a_line_from_the_usual_origin_is_left_alone(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-H1", lodge=True)
        _line(cli, "DECL-H2", lodge=True)
        _line(cli, "DECL-D")
        assert _json(cli("report", "origin-check"))["flagged"] == 0

    def test_the_description_is_compared_without_case_or_spacing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-H1", description="Laptop computer", lodge=True)
        _line(cli, "DECL-H2", description="LAPTOP   COMPUTER", lodge=True)
        _line(cli, "DECL-D", description=" laptop computer ", origin="CN")
        assert _json(cli("report", "origin-check"))["flagged"] == 1

    def test_a_description_with_too_little_history_is_left_alone(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-H1", lodge=True)
        _line(cli, "DECL-D", origin="CN")
        assert _json(cli("report", "origin-check"))["flagged"] == 0

    def test_a_lower_minimum_brings_the_short_history_back(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-H1", lodge=True)
        _line(cli, "DECL-D", origin="CN")
        payload = _json(cli("report", "origin-check", "--min-samples", "1"))
        assert payload["flagged"] == 1

    def test_a_line_with_no_history_is_not_flagged(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-D", origin="CN", description="Something never seen")
        assert _json(cli("report", "origin-check"))["flagged"] == 0

    def test_the_trader_filter_narrows_the_read(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-H1", lodge=True)
        _line(cli, "DECL-H2", lodge=True)
        _line(cli, "DECL-D", origin="CN")
        assert _json(cli("report", "origin-check", "--trader", "ACME"))["flagged"] == 1

    def test_the_preference_count_starts_at_none(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _line(cli, "DECL-H1", lodge=True)
        _line(cli, "DECL-H2", lodge=True)
        _line(cli, "DECL-D", origin="CN")
        assert _json(cli("report", "origin-check"))["with_preference"] == 0


class TestRefusals:
    def test_a_minimum_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "origin-check", "--min-samples", "0").code != 0

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "origin-check", "--limit", "0").code != 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "origin-check", "--trader", "NOPE").code != 0
