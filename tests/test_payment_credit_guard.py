"""One guard decides whether a payment still holds money to allocate.

Spreading a payment's credit and previewing the spread asked the same two questions and each
wrote the refusal out. Now both call the same guard, so a payment that cannot be allocated is
refused in the same words whichever command asked.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult
from tests.factories import Factories


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code in (0, 1), result.text
    assert result.payload is not None
    return result.payload


def _settled_payment(cli: Callable[..., CliResult], make: Factories) -> str:
    """A payment whose money is entirely applied to the charge it was recorded for."""
    make.lodged()
    aging = cli("report", "aging").payload
    assert aging is not None
    balance = str(aging["rows"][0]["balance"]).replace("$", "").replace(",", "")
    return make.payment(amount=balance, allocate=True)


class TestTheGuard:
    def test_a_payment_with_money_is_allocatable(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = make.payment(amount="250.00")
        plan = _json(cli("payment", "allocate", "--payment", payment, "--dry-run"))
        assert plan["dry_run"] is True

    def test_a_fully_allocated_payment_is_refused_by_the_plan(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = _settled_payment(cli, make)
        assert cli("payment", "allocate", "--payment", payment, "--dry-run").code != 0

    def test_a_fully_allocated_payment_is_refused_by_the_run(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = _settled_payment(cli, make)
        assert cli("payment", "allocate", "--payment", payment).code != 0

    def test_a_reversed_payment_is_refused_by_the_plan(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = make.payment(amount="250.00")
        assert cli("payment", "reverse", "--payment", payment, "--reason", "bounced").code == 0
        assert cli("payment", "allocate", "--payment", payment, "--dry-run").code != 0

    def test_a_reversed_payment_is_refused_by_the_run(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = make.payment(amount="250.00")
        assert cli("payment", "reverse", "--payment", payment, "--reason", "bounced").code == 0
        assert cli("payment", "allocate", "--payment", payment).code != 0

    def test_the_plan_and_the_run_refuse_the_same_code(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = make.payment(amount="250.00")
        cli("payment", "reverse", "--payment", payment, "--reason", "bounced")
        assert (
            cli("payment", "allocate", "--payment", payment, "--dry-run").code
            == cli("payment", "allocate", "--payment", payment).code
        )
