"""Every surface that says what a trader owes says the same number.

The canonical rule is `ledger.balances.balance_for` plus `REMAINING_CENTS`. A report that adds the
numbers up itself drifts the first time one of them learns something the other did not, and the
broker chases a balance the desk does not recognise.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheBalance:
    def test_trader_duty_matches_the_aging_report(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        duty = cli("trader", "duty", "ACME").payload["outstanding_total"]
        aging = cli("report", "aging").payload
        assert _cents(duty) == _cents(aging["total_outstanding"])
        assert _cents(duty) == _cents(aging["rows"][0]["balance"])

    def test_a_payment_moves_both_the_same_way(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        before = _cents(cli("trader", "duty", "ACME").payload["outstanding_total"])
        assert (
            cli(
                "payment",
                "record",
                "--trader",
                "ACME",
                "--amount",
                "1.00",
                "--method",
                "transfer",
                "--received-at",
                "2026-03-05T10:00:00Z",
            ).code
            == 0
        )
        after = _cents(cli("trader", "duty", "ACME").payload["outstanding_total"])
        aging = cli("report", "aging").payload
        assert before - after == 100
        assert _cents(aging["total_outstanding"]) == after

    def test_a_write_off_leaves_both_at_zero(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        total = cli("trader", "duty", "ACME").payload["outstanding_total"]
        assert (
            cli(
                "declaration",
                "write-off",
                "--declaration",
                number,
                "--amount",
                str(total),
                "--reason",
                "uncollectable",
            ).code
            == 0
        )
        assert _cents(cli("trader", "duty", "ACME").payload["outstanding_total"]) == 0
        assert _cents(cli("report", "aging").payload["total_outstanding"]) == 0

    def test_the_statement_agrees_with_the_duty(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        duty = _cents(cli("trader", "duty", "ACME").payload["outstanding_total"])
        statement = cli("report", "statement", "--trader", "ACME").payload
        closing = statement.get("closing_balance", statement.get("balance"))
        assert _cents(closing) == duty
