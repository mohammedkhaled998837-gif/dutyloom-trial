"""The month's cash report and the payments behind it are one ledger read twice.

`report cash` groups the money received in a month; `payment list` names each receipt. The totals have
to match, or the desk's day book and its report disagree about the same money.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def test_the_month_total_is_the_sum_of_the_payments(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="10.00", allocate=False)
    make.payment(amount="15.50", allocate=False)
    cash = cli("report", "cash", "--month", "2026-03")
    payments = cli("payment", "list", "--trader", "ACME")
    assert cash.code == 0
    assert payments.code == 0
    assert cash.payload is not None
    assert payments.payload is not None
    total = sum(_cents(row["amount"]) for row in payments.payload["rows"])
    assert total == _cents(cash.payload["received"]["total"])
    assert cash.payload["received"]["count"] == len(payments.payload["rows"])
