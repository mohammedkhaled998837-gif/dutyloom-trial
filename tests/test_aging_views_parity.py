"""The per-declaration ageing view and the per-trader one add up to the same money.

The desk works the declaration list and the broker reads the trader one. A trader total that does
not equal the sum of his declarations is either work nobody sees or money nobody chases.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheViews:
    def test_the_two_views_total_the_same(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        make.lodged("DECL-2")
        by_declaration = cli("report", "aging").payload
        by_trader = cli("report", "aging-by-trader").payload
        rows_total = sum(_cents(row["total"]) for row in by_trader["rows"])
        assert rows_total == _cents(by_declaration["total_outstanding"])

    def test_one_trader_owns_every_row(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        by_trader = cli("report", "aging-by-trader").payload
        assert [row["trader"] for row in by_trader["rows"]] == ["ACME"]
