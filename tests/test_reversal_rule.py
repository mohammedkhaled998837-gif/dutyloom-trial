"""A payment is reversed once, and the second attempt is refused the same way."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_a_reversed_payment_is_refused(self, cli: Callable[..., CliResult], make: Factories) -> None:
        payment = make.payment(amount="100.00")
        assert cli("payment", "reverse", "--payment", payment, "--reason", "bounced").code == 0
        again = cli("payment", "reverse", "--payment", payment, "--reason", "bounced twice")
        assert again.code != 0

    def test_the_first_reversal_still_works(self, cli: Callable[..., CliResult], make: Factories) -> None:
        payment = make.payment(amount="100.00")
        assert cli("payment", "reverse", "--payment", payment, "--reason", "bounced").code == 0

    def test_the_second_attempt_does_not_change_the_record(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = make.payment(amount="100.00")
        cli("payment", "reverse", "--payment", payment, "--reason", "bounced")
        before = cli("payment", "show", "--payment", payment).payload
        cli("payment", "reverse", "--payment", payment, "--reason", "bounced twice")
        after = cli("payment", "show", "--payment", payment).payload
        assert before == after
