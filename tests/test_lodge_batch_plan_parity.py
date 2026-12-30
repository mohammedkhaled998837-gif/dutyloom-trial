"""A batch plan shows the charge the batch would raise.

The dry run reported the declaration as lodged with an empty total, so a broker planning a
consignment saw which files would go and not what they would cost. The plan now reads the same
preview the single lodgement reads.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-B1", price: str = "100") -> None:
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
        "1",
        "--unit-price",
        price,
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


class TestThePlan:
    def test_the_plan_carries_the_charge(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        payload = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1", "--dry-run"))
        row = payload["lodged_rows"][0]
        assert row["total"] != ""
        assert row["total"].startswith("$")

    def test_the_plan_matches_what_the_lodge_charges(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        plan = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1", "--dry-run"))
        real = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1"))
        assert plan["lodged_rows"][0]["total"] == real["lodged_rows"][0]["total"]

    def test_the_plan_writes_nothing(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1", "--dry-run"))
        shown = _json(cli("declaration", "show", "--declaration", "DECL-B1"))["rows"][0]
        assert shown["state"] == "draft"
        assert shown["assessments"] == []

    def test_a_file_that_is_not_ready_is_still_left_behind(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-E", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        plan = cli("declaration", "lodge-batch", "--shipment", "SHP-1", "--dry-run")
        # A batch that leaves a file behind exits non-zero, so the payload is read directly.
        assert plan.payload is not None
        assert plan.payload["left_behind"] == 1

    def test_the_plan_and_the_run_agree_on_the_count(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        plan = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1", "--dry-run"))
        real = _json(cli("declaration", "lodge-batch", "--shipment", "SHP-1"))
        assert plan["lodged"] == real["lodged"]
