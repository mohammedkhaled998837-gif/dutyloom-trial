"""Money that moves is money above zero, and the refusal is one refusal.

A payment, a recovery, a credit refund and a refund claim each refused a zero or negative amount
with its own sentence, in the service and again in the store. `money.require_positive` holds the
rule and names what the caller was doing, so the two doors cannot drift apart.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, require_not_negative, require_positive
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_zero_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_positive(Money(0), what="payment")
        assert caught.value.code is ErrorCode.INVALID_MONEY

    def test_the_refusal_names_the_thing(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_positive(Money(0), what="recovery")
        assert "recovery" in caught.value.message

    def test_a_negative_amount_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            require_positive(Money(-500), what="credit refund")

    def test_a_positive_amount_passes(self) -> None:
        assert require_positive(Money(1), what="payment").cents == 1

    def test_zero_is_allowed_where_zero_means_free(self) -> None:
        assert require_not_negative(Money(0), what="unit price").cents == 0

    def test_below_zero_is_not(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_not_negative(Money(-1), what="unit price")
        assert caught.value.code is ErrorCode.INVALID_MONEY


class TestEveryDoor:
    def test_the_payment_command_refuses_nothing(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        assert (
            cli(
                "payment",
                "record",
                "--trader",
                "ACME",
                "--amount",
                "0",
                "--method",
                "transfer",
                "--received-at",
                "2026-03-02T09:00:00Z",
            ).code
            != 0
        )

    def test_the_recovery_command_refuses_nothing(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        cli("declaration", "write-off", "--declaration", number, "--reason", "uncollectable")
        result = cli(
            "declaration",
            "recover",
            "--declaration",
            number,
            "--amount",
            "0",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T09:00:00Z",
        )
        assert result.code == 2


class TestTheUnitPrice:
    """A free line is allowed; a line that pays the trader back is not."""

    def test_a_quote_refuses_a_negative_price(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "quote",
                "add",
                "--trader",
                "ACME",
                "--heading",
                "8471.30",
                "--quantity",
                "1",
                "--unit-price",
                "-5.00",
            ).code
            == 2
        )

    def test_a_zero_price_is_not_the_sign_check(self) -> None:
        """The helper lets a free line through; whatever refuses it later is another rule."""
        assert require_not_negative(Money(0), what="unit price").cents == 0
