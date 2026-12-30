"""`make.paid` gives a declaration the money is already in for.

Three tests built that state by hand, and each of them worked out the amount to pay on its own.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


class TestTheFactory:
    def test_it_leaves_the_declaration_paid(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.paid()
        shown = cli("declaration", "show", "--declaration", number).payload["rows"][0]
        assert shown["state"] == "paid"
        assert cli("report", "aging").payload["rows"] == []

    def test_it_leaves_no_money_unapplied(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.paid()
        rows = cli("payment", "list", "--trader", "ACME").payload["rows"]
        assert [row["unallocated"] for row in rows] == ["$0.00"]
