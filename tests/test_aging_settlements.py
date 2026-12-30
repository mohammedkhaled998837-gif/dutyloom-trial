"""The aging row, its bucket and the whole report share the ledger's balance."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.clock import FixedClock
from dutyloom.ledger.balances import Balance
from dutyloom.money import Money
from dutyloom.reports.aging import OutstandingRow
from tests.conftest import CliResult
from tests.factories import Factories


@pytest.mark.parametrize(
    ("paid", "refunded", "written_off", "voided", "expected"),
    [
        (0, 0, 0, False, 1000),
        (200, 100, 0, False, 800),
        (200, 0, 300, False, 500),
        (200, 100, 300, False, 500),
        (200, 100, 700, False, 100),
        (900, 200, 0, False, 100),
        (200, 100, 300, True, 0),
    ],
)
def test_aging_matches_ledger(
    clock: FixedClock, paid: int, refunded: int, written_off: int, voided: bool, expected: int
) -> None:
    ledger = Balance(Money(1000), Money(paid), Money(refunded), Money(written_off), voided)
    row = OutstandingRow(
        declaration_number="D-1",
        trader_code="ACME",
        lodged_at=clock.now(),
        age_days=0,
        total=ledger.total,
        paid=ledger.paid,
        refunded=ledger.refunded,
        written_off=ledger.written_off,
        recovered=Money.zero(),
        voided=ledger.voided,
    )
    assert row.balance == ledger.outstanding == Money(expected)


def test_abandoned_charge_is_zero_even_when_listed(
    pinned: FixedClock, cli: Callable[..., CliResult], make: Factories
) -> None:
    number = make.lodged()
    amount = cli("report", "aging").first()["balance"].strip("$").replace(",", "")
    make.write_off(number, amount=amount)
    assert cli("report", "aging").payload["rows"] == []
    listed = cli("report", "aging", "--include-abandoned").payload
    assert listed["rows"][0]["balance"] == "$0.00"
    assert listed["buckets"][0]["count"] == 1
    assert listed["buckets"][0]["balance"] == listed["total_outstanding"] == "$0.00"
