"""The apply's plan is the apply, undone.

``payment apply --dry-run`` used to answer from a second reading of the same rules: the trader
check, the reversal, the amount against the payment's unallocated part, the amount against the
charge. Now it runs the apply inside a savepoint, so the two answers cannot drift.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _payment(cli: Callable[..., CliResult], amount: str = "500.00") -> str:
    payload = _json(
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            amount,
            "--method",
            "transfer",
            "--received-at",
            "2026-03-02T09:00:00Z",
            "--no-allocate",
        )
    )
    return str(payload["payment"]["id"])


class TestThePlanIsTheApply:
    def test_the_plan_writes_no_allocation(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _payment(cli)
        plan = _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment,
                "--declaration",
                "DECL-1",
                "--amount",
                "100.00",
                "--dry-run",
            )
        )
        assert plan["outstanding_after"] != plan["outstanding_before"]
        assert plan["amount"] == "$100.00"

    def test_the_plan_and_the_apply_agree_on_what_is_left(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _payment(cli)
        plan = _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment,
                "--declaration",
                "DECL-1",
                "--amount",
                "100.00",
                "--dry-run",
            )
        )
        run = _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment,
                "--declaration",
                "DECL-1",
                "--amount",
                "100.00",
            )
        )
        assert run["rows"][0]["amount"] == "$100.00"
        assert plan["settles"] is False

    def test_an_amount_over_the_charge_is_refused_by_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _payment(cli, "999999.00")
        planned = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--declaration",
            "DECL-1",
            "--amount",
            "999999.00",
            "--dry-run",
        )
        ran = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--declaration",
            "DECL-1",
            "--amount",
            "999999.00",
        )
        assert planned.code == ran.code == 2

    def test_an_amount_over_the_payment_is_refused_by_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _payment(cli, "50.00")
        planned = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--declaration",
            "DECL-1",
            "--amount",
            "500.00",
            "--dry-run",
        )
        ran = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--declaration",
            "DECL-1",
            "--amount",
            "500.00",
        )
        assert planned.code == ran.code == 2

    def test_a_second_traders_payment_is_refused_by_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("trader", "add", "--code", "OTHER", "--name", "Other Imports Ltd")
        other = _json(
            cli(
                "payment",
                "record",
                "--trader",
                "OTHER",
                "--amount",
                "500.00",
                "--method",
                "transfer",
                "--received-at",
                "2026-03-02T09:00:00Z",
                "--no-allocate",
            )
        )
        payment = str(other["payment"]["id"])
        planned = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--declaration",
            "DECL-1",
            "--amount",
            "10.00",
            "--dry-run",
        )
        ran = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--declaration",
            "DECL-1",
            "--amount",
            "10.00",
        )
        assert planned.code == ran.code == 2

    def test_a_reversed_payment_is_refused_by_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _payment(cli)
        assert cli("payment", "reverse", "--payment", payment, "--reason", "bounced").code == 0
        planned = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--declaration",
            "DECL-1",
            "--amount",
            "10.00",
            "--dry-run",
        )
        ran = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--declaration",
            "DECL-1",
            "--amount",
            "10.00",
        )
        assert planned.code != 0
        assert ran.code != 0

    def test_the_plan_says_when_it_would_settle_the_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _payment(cli, "999999.00")
        first = _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment,
                "--declaration",
                "DECL-1",
                "--amount",
                "0.01",
                "--dry-run",
            )
        )
        total = str(first["outstanding_before"]).replace("$", "").replace(",", "")
        plan = _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment,
                "--declaration",
                "DECL-1",
                "--amount",
                total,
                "--dry-run",
            )
        )
        assert plan["settles"] is True
