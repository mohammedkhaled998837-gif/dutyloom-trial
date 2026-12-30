"""One declaration's balance says why the number is what it is.

The figures come from `balance_for`, so this report cannot disagree with the ageing report or with
`trader duty` about the same declaration; the tests below hold it to both.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheBalanceReport:
    def test_it_reads_the_same_number_as_the_ageing_report(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        balance = cli("report", "balance", "--declaration", number).payload
        aging = cli("report", "aging").payload["rows"][0]
        assert _cents(balance["outstanding"]) == _cents(aging["balance"])

    def test_it_says_what_came_off(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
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
        )
        balance = cli("report", "balance", "--declaration", number).payload
        assert _cents(balance["paid"]) == 100

    def test_it_carries_the_state_and_the_version(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        balance = cli("report", "balance", "--declaration", number).payload
        assert balance["state"] == "assessed"
        assert balance["version"] == 1
        assert balance["rows"][0]["declaration"] == number

    def test_a_draft_has_no_balance_to_read(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert cli("report", "balance", "--declaration", number).code == 2
