"""What has to be collected before a consignment can go.

Release happens declaration by declaration and only once the charge is paid, so the desk needs
one answer: which declarations can go now and how much money stands between it and the rest.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    """The plan answers with exit 1 while something is still owed, so both codes are read."""
    assert result.code in (0, 1), result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult], amount: str) -> None:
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


class TestReleasePlan:
    def test_an_assessed_declaration_is_waiting_on_its_money(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "release-plan", "--shipment", "SHP-1"))
        assert payload["waiting"] == 1
        assert payload["ready"] == 0
        assert payload["to_collect"] == "$889.83"

    def test_paying_it_puts_it_in_the_ready_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "889.83")
        payload = _json(cli("report", "release-plan", "--shipment", "SHP-1"))
        assert payload["ready"] == 1
        assert payload["to_collect"] == "$0.00"

    def test_a_released_declaration_is_counted_not_planned(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "889.83")
        assert cli("declaration", "release", "--declaration", "DECL-1").code == 0
        payload = _json(cli("report", "release-plan", "--shipment", "SHP-1"))
        assert payload["released"] == 1
        assert payload["ready"] == 0
        assert payload["cleared"] is True

    def test_a_draft_is_not_in_the_plan(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert (
            cli(
                "declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR"
            ).code
            == 0
        )
        payload = _json(cli("report", "release-plan", "--shipment", "SHP-1"))
        assert payload["ready"] == 0
        assert payload["waiting"] == 0

    def test_the_row_carries_the_charge_and_what_is_left(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        row = _json(cli("report", "release-plan", "--shipment", "SHP-1"))["waiting_rows"][0]
        assert row["total"] == "$889.83"
        assert row["outstanding"] == "$889.83"
        assert row["trader"] == "ACME"

    def test_a_part_payment_reduces_what_is_left(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "300.00")
        payload = _json(cli("report", "release-plan", "--shipment", "SHP-1"))
        assert payload["to_collect"] == "$589.83"


class TestRefusals:
    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "release-plan", "--shipment", "SHP-404").code != 0
