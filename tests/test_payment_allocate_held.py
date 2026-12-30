"""Putting the money the broker holds onto the charges it answers.

Money recorded and never applied makes the ageing report chase charges the money in hand
already answers, so the sweep applies it oldest first.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult], amount: str, trader: str = "ACME") -> str:
    paid = cli(
        "payment",
        "record",
        "--trader",
        trader,
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
        "--no-allocate",
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


class TestSweep:
    def test_held_money_settles_the_open_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "889.83")
        payload = _json(cli("payment", "allocate-held"))
        assert payload["payments"] == 1
        assert payload["applied"] == "$889.83"

    def test_the_charge_is_settled_afterwards(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "889.83")
        cli("payment", "allocate-held")
        assert _json(cli("declaration", "summary", "DECL-1"))["outstanding"] == "$0.00"

    def test_money_over_the_charge_stays_as_credit(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "1200.00")
        payload = _json(cli("payment", "allocate-held"))
        assert payload["rows"][0]["applied"] == "$889.83"
        assert payload["rows"][0]["left"] == "$310.17"

    def test_the_sweep_names_the_declarations_it_settled(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "500.00")
        row = _json(cli("payment", "allocate-held"))["rows"][0]
        assert row["declarations"] == ["DECL-1"]

    def test_a_dry_run_applies_nothing(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _pay(cli, "500.00")
        payload = _json(cli("payment", "allocate-held", "--dry-run"))
        assert payload["dry_run"] is True
        assert payload["applied"] == "$500.00"
        assert _json(cli("report", "unapplied"))["total"] == "$500.00"

    def test_money_with_no_charge_to_claim_it_is_left_alone(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "500.00")
        payload = _json(cli("payment", "allocate-held"))
        assert payload["payments"] == 0
        assert _json(cli("report", "unapplied"))["total"] == "$500.00"

    def test_one_trader_can_be_swept_alone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "100.00")
        payload = _json(cli("payment", "allocate-held", "--trader", "ACME"))
        assert payload["payments"] == 1


class TestRefusals:
    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "allocate-held", "--trader", "NOPE").code != 0
