"""Dwell: how long goods sat between arriving and clearing."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _cleared(cli: Callable[..., CliResult]) -> None:
    """A shipment that arrived, was declared, paid and released."""
    created = cli(
        "declaration",
        "create",
        "--number",
        "DECL-D1",
        "--shipment",
        "SHP-1",
        "--currency",
        "EUR",
    )
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-D1",
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    assert cli("shipment", "arrive", "SHP-1").code == 0
    assert cli("declaration", "lodge", "--declaration", "DECL-D1").code == 0
    assert cli("declaration", "assess", "--declaration", "DECL-D1").code == 0
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        str(
            _json(cli("declaration", "show", "--declaration", "DECL-D1"))["rows"][0]["assessments"][-1][
                "total"
            ]
        ).lstrip("$"),
        "--method",
        "transfer",
        "--received-at",
        "2026-12-20T10:00:00Z",
    )
    assert paid.code == 0, paid.text
    released = cli("declaration", "release", "--declaration", "DECL-D1")
    assert released.code == 0, released.text


class TestDwell:
    def test_nothing_to_read_with_no_shipments(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "dwell"))
        assert payload["cleared"] == 0
        assert payload["waiting"] == 0
        assert payload["average_cleared_days"] == 0

    def test_a_released_shipment_has_a_dwell_time(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _cleared(cli)
        payload = _json(cli("report", "dwell"))
        assert payload["cleared"] == 1
        row = payload["rows"][0]
        assert row["cleared"] is True
        assert row["shipment"] == "SHP-1"
        assert row["trader"] == "ACME"
        assert row["days"] >= 0

    def test_an_arrived_shipment_still_waiting_is_reported_apart(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "arrive", "SHP-1").code == 0
        payload = _json(cli("report", "dwell"))
        assert payload["waiting"] == 1
        assert payload["cleared"] == 0
        row = payload["rows"][0]
        assert row["cleared"] is False
        assert row["released_at"] is None
        assert payload["longest_wait"] == row["days"]

    def test_a_shipment_not_yet_arrived_is_not_waiting(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "dwell"))
        assert payload["rows"] == []

    def test_the_average_is_over_the_cleared_ones(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _cleared(cli)
        payload = _json(cli("report", "dwell"))
        assert payload["average_cleared_days"] == payload["rows"][0]["days"]

    def test_the_cleared_rows_come_before_the_waiting_ones(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _cleared(cli)
        added = cli(
            "shipment",
            "add",
            "--reference",
            "SHP-W",
            "--trader",
            "ACME",
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-02-01T09:00:00Z",
        )
        assert added.code == 0, added.text
        assert cli("shipment", "arrive", "SHP-W").code == 0
        payload = _json(cli("report", "dwell"))
        assert payload["cleared"] == 1
        assert payload["waiting"] == 1
        assert payload["rows"][0]["shipment"] == "SHP-1"
