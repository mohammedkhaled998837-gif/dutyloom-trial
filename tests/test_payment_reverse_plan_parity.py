"""A reversal can be seen before the money moves back.

`payment reverse` puts a returned payment's money back on the declarations it had settled. The
plan runs the same reversal inside a savepoint and rolls it back, so the report names the
declarations that would owe again and nothing moves.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


class TestThePlan:
    def test_the_plan_leaves_the_payment_alone(self, cli: Callable[..., CliResult], make: Factories) -> None:
        payment = make.payment(amount="25.00")
        planned = cli("payment", "reverse", "--payment", payment, "--reason", "bounced", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        shown = cli("payment", "show", "--payment", payment).payload
        assert shown["rows"][0]["reversed_at"] is None

    def test_the_write_reverses_it(self, cli: Callable[..., CliResult], make: Factories) -> None:
        payment = make.payment(amount="25.00")
        assert cli("payment", "reverse", "--payment", payment, "--reason", "bounced").code == 0
        shown = cli("payment", "show", "--payment", payment).payload
        assert shown["rows"][0]["reversed_at"] is not None

    def test_the_plan_refuses_a_second_reversal_like_the_write(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = make.payment(amount="25.00")
        cli("payment", "reverse", "--payment", payment, "--reason", "bounced")
        planned = cli("payment", "reverse", "--payment", payment, "--reason", "bounced again", "--dry-run")
        written = cli("payment", "reverse", "--payment", payment, "--reason", "bounced again")
        assert planned.code == written.code == 2
