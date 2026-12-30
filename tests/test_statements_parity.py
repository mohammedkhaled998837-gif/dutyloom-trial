"""The statement for one trader and the list of statements agree.

`report statements` is the pile the desk posts at a month end and `report statement` is the one it
opens when a trader rings. They read the same ledger, so the closing balance in the pile has to be
the closing balance on the page.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheStatements:
    def test_the_pile_and_the_page_agree(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        page = cli("report", "statement", "--trader", "ACME").payload
        pile = cli("report", "statements").payload
        assert pile["rows"], pile
        row = pile["rows"][0]
        closing = page.get("closing_balance", page.get("balance"))
        assert _cents(row["closing_balance"]) == _cents(closing)

    def test_a_payment_shows_in_both(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        before = _cents(cli("report", "statements").payload["rows"][0]["closing_balance"])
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
        after = _cents(cli("report", "statements").payload["rows"][0]["closing_balance"])
        page = cli("report", "statement", "--trader", "ACME").payload
        closing = page.get("closing_balance", page.get("balance"))
        assert before - after == 100
        assert _cents(closing) == after
