"""Releasing a consignment's paid declarations in one pass.

The desk at the port releases them together as the money lands, and a declaration that is still
short is left exactly as it was and named with the reason.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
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


class TestReleaseBatch:
    def test_a_paid_declaration_is_released(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "889.83")
        payload = _json(cli("declaration", "release-batch", "--shipment", "SHP-1"))
        assert payload["released"] == 1
        assert payload["left_behind"] == 0

    def test_the_declaration_is_released_afterwards(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "889.83")
        cli("declaration", "release-batch", "--shipment", "SHP-1")
        assert _json(cli("declaration", "summary", "DECL-1"))["state"] == "released"

    def test_an_unpaid_declaration_is_left_with_its_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "release-batch", "--shipment", "SHP-1"))
        assert payload["released"] == 0
        assert payload["left_rows"][0]["waiting_on"] == ["not paid"]

    def test_a_held_declaration_is_left_even_when_paid(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "889.83")
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection").code == 0
        payload = _json(cli("declaration", "release-batch", "--shipment", "SHP-1"))
        assert payload["released"] == 0
        assert "held" in payload["left_rows"][0]["waiting_on"]

    def test_a_dry_run_releases_nothing(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _pay(cli, "889.83")
        payload = _json(cli("declaration", "release-batch", "--shipment", "SHP-1", "--dry-run"))
        assert payload["released"] == 1
        assert _json(cli("declaration", "summary", "DECL-1"))["state"] == "paid"

    def test_a_draft_is_not_released(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert (
            cli(
                "declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR"
            ).code
            == 0
        )
        payload = _json(cli("declaration", "release-batch", "--shipment", "SHP-1"))
        assert payload["released"] == 0
        assert payload["left_behind"] == 0


class TestRefusals:
    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "release-batch", "--shipment", "SHP-404").code != 0
