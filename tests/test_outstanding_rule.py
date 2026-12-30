"""One answer to "what is owed", wherever the question is asked.

The ledger, the payment allocator and the plan builder each answered it, and only the ledger
counted refunds and write-offs. The other two would put money on a charge nobody owes.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.ledger.balances import outstanding_cents
from dutyloom.money import Money
from tests.conftest import CliResult
from tests.factories import Factories


def _assessment(cli: Callable[..., CliResult], number: str) -> str:
    shown = _json(cli("declaration", "show", "--declaration", number))
    return str(shown["rows"][0]["assessments"][0]["id"])


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code in (0, 1), result.text
    assert result.payload is not None
    return result.payload


class TestTheArithmetic:
    def test_everything_settled_owes_nothing(self) -> None:
        assert outstanding_cents(Money(1000), Money(1000)).cents == 0

    def test_part_of_it_settled_leaves_the_rest(self) -> None:
        assert outstanding_cents(Money(1000), Money(400)).cents == 600

    def test_nothing_is_ever_negative(self) -> None:
        assert outstanding_cents(Money(1000), Money(1500)).cents == 0

    def test_a_voided_charge_owes_nothing(self) -> None:
        assert outstanding_cents(Money(1000), Money(0), voided=True).cents == 0


class TestTheAllocatorAsksTheLedger:
    def test_money_is_not_put_on_a_written_off_charge(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        aging = _json(cli("report", "aging"))["rows"][0]
        amount = str(aging["balance"]).replace("$", "").replace(",", "")
        assert (
            cli(
                "declaration",
                "write-off",
                "--declaration",
                number,
                "--amount",
                amount,
                "--reason",
                "customer gone",
            ).code
            == 0
        )
        payment = make.payment(amount="500.00")
        applied = cli("payment", "apply", "--payment", payment, "--declaration", number, "--amount", "10.00")
        assert applied.code != 0

    def test_a_settled_charge_takes_no_more_money(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        aging = _json(cli("report", "aging"))["rows"][0]
        amount = str(aging["balance"]).replace("$", "").replace(",", "")
        make.payment(amount=amount, allocate=True)
        payment = make.payment(amount="500.00")
        assert (
            cli("payment", "apply", "--payment", payment, "--declaration", number, "--amount", "10.00").code
            != 0
        )


class TestThePlanAsksTheLedger:
    def test_a_charge_that_owes_nothing_cannot_be_scheduled(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        aging = _json(cli("report", "aging"))["rows"][0]
        amount = str(aging["balance"]).replace("$", "").replace(",", "")
        assert (
            cli(
                "declaration",
                "write-off",
                "--declaration",
                number,
                "--amount",
                amount,
                "--reason",
                "customer gone",
            ).code
            == 0
        )
        planned = cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli, number),
            "--instalments",
            "3",
            "--first-due",
            "2026-04-01",
        )
        assert planned.code != 0

    def test_a_charge_that_owes_something_can_be_scheduled(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        planned = cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli, number),
            "--instalments",
            "3",
            "--first-due",
            "2026-04-01",
        )
        assert planned.code == 0
