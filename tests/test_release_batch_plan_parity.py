"""The release batch's plan is the release batch, undone.

The plan used to walk its own copy of the release rules - held, paid, outstanding - and then say
"released" for anything that passed them. Now every declaration goes through the release itself
inside a savepoint, so the plan cannot promise a release the run would refuse.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    # A batch that leaves a declaration behind exits 1 and still prints the payload.
    assert result.code in (0, 1), result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult]) -> None:
    # More than the charge owes: the excess stays as unallocated credit, and the point of the
    # test is that the charge is settled, not that the payment was exact.
    amount = "100000.00"
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text


class TestThePlanIsTheBatch:
    def test_the_plan_releases_what_the_run_releases(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli)
        plan = _json(cli("declaration", "release-batch", "--shipment", "SHP-1", "--dry-run"))
        run = _json(cli("declaration", "release-batch", "--shipment", "SHP-1"))
        assert plan["released"] == run["released"] == 1

    def test_the_plan_writes_nothing(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _pay(cli)
        _json(cli("declaration", "release-batch", "--shipment", "SHP-1", "--dry-run"))
        shown = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]
        assert shown["state"] == "paid"

    def test_an_unpaid_declaration_is_left_in_the_plan_too(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = _json(cli("declaration", "release-batch", "--shipment", "SHP-1", "--dry-run"))
        run = _json(cli("declaration", "release-batch", "--shipment", "SHP-1"))
        assert plan["released"] == run["released"] == 0
        assert plan["left_rows"][0]["waiting_on"] == run["left_rows"][0]["waiting_on"]

    def test_a_held_declaration_is_left_in_the_plan_too(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli)
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection").code == 0
        plan = _json(cli("declaration", "release-batch", "--shipment", "SHP-1", "--dry-run"))
        assert plan["released"] == 0
        assert "held" in plan["left_rows"][0]["waiting_on"]

    def test_the_plan_names_the_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli)
        plan = _json(cli("declaration", "release-batch", "--shipment", "SHP-1", "--dry-run"))
        assert plan["released_rows"][0]["declaration"] == "DECL-1"

    def test_the_shipment_is_still_open_after_the_plan(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli)
        _json(cli("declaration", "release-batch", "--shipment", "SHP-1", "--dry-run"))
        shown = _json(cli("shipment", "show", "SHP-1"))["rows"][0]
        assert shown["status"] in {"expected", "arrived"}

    def test_the_run_closes_the_shipment_once_the_releases_land(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli)
        _json(cli("declaration", "release-batch", "--shipment", "SHP-1"))
        shown = _json(cli("shipment", "show", "SHP-1"))["rows"][0]
        assert shown["status"] == "cleared"
