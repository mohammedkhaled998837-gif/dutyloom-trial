"""What a trader owes and what the broker holds for them.

The number a trader asks for on the phone is net: what they owe less the money the
broker is holding for them.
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


class TestBalance:
    def test_a_clean_trader_owes_nothing(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("trader", "balance", "ACME"))
        assert payload["trader"] == "ACME"
        assert payload["outstanding"] == "$0.00"
        assert payload["net"] == "$0.00"

    def test_the_duty_owed_shows_as_outstanding(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("trader", "balance", "ACME"))
        assert payload["outstanding"] == lodged["total"]
        assert payload["net"] == lodged["total"]

    def test_credit_held_takes_the_net_down(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        held = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "50.00",
            "--method",
            "transfer",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
            "--no-allocate",
        )
        assert held.code == 0, held.text
        payload = _json(cli("trader", "balance", "ACME"))
        assert payload["credit"] == "$50.00"
        assert payload["net"] != payload["outstanding"]

    def test_paying_it_all_leaves_nothing_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("trader", "balance", "ACME"))
        assert payload["outstanding"] == "$0.00"
        assert payload["net"] == "$0.00"

    def test_a_plan_shows_beside_the_balance(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli(
                "payment",
                "plan-open",
                "--assessment",
                lodged["assessment_id"],
                "--instalments",
                "3",
                "--first-due",
                "2026-04-01",
            ).code
            == 0
        )
        payload = _json(cli("trader", "balance", "ACME"))
        assert payload["plans_outstanding"] == lodged["total"]

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "balance", "NOPE").code != 0
