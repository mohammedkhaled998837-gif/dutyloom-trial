"""A write-off, a recovery and a restore move the same debt three times.

The debt is abandoned, part of it comes back as money, and then the abandonment itself is undone.
The number the desk reads after each step is the balance, so that is what each case checks.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


def _owed(cli: Callable[..., CliResult]) -> int:
    return _cents(cli("trader", "duty", "ACME").payload["outstanding_total"])


class TestTheDebt:
    def test_a_write_off_takes_it_off_the_book(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        total = cli("trader", "duty", "ACME").payload["outstanding_total"]
        make.write_off(number, amount=str(total))
        assert _owed(cli) == 0
        aging = cli("report", "aging").payload
        assert aging["rows"] == []

    def test_a_recovery_does_not_put_the_debt_back(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        """Money arriving after the write-off is a recovery, not a debt that returned."""
        number = make.lodged()
        total = cli("trader", "duty", "ACME").payload["outstanding_total"]
        make.write_off(number, amount=str(total))
        assert (
            cli(
                "declaration",
                "recover",
                "--declaration",
                number,
                "--amount",
                "1.00",
                "--method",
                "transfer",
                "--received-at",
                "2026-03-06T10:00:00Z",
            ).code
            == 0
        )
        assert _owed(cli) == 0

    def test_a_restore_owes_the_debt_again(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        total = _owed(cli)
        make.write_off(number, amount=str(total / 100))
        assert _owed(cli) == 0
        assert cli("declaration", "restore", "--declaration", number, "--reason", "mistake").code == 0
        assert _owed(cli) == total
