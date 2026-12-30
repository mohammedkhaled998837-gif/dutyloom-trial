"""The forecast, the ageing report and the trader's balance are three readings of one debt.

The forecast splits what is owed by when it is due; the ageing splits it by how late it is; the
balance nets it against credit. All three read the same ledger, so the totals have to be the same
number or an operator has three answers to one question.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def test_the_three_readings_total_the_same(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="100.00", allocate=True)
    forecast = cli("report", "forecast")
    aging = cli("report", "aging")
    balance = cli("trader", "balance", "ACME")
    assert forecast.code == 0
    assert aging.code == 0
    assert balance.code == 0
    assert forecast.payload is not None
    assert aging.payload is not None
    assert balance.payload is not None
    assert _cents(forecast.payload["total"]) == _cents(aging.payload["total_outstanding"])
    assert _cents(balance.payload["net"]) == _cents(aging.payload["total_outstanding"])
