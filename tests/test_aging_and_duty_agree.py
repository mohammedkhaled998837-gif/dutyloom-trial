"""The ageing report and the trader's duty list are two views of one balance, and they must match.

The ageing report buckets what is owed by how late it is; the duty list names the charge. Both read
`balance_for`, so a payment that half-settles a charge has to show up in both the same way.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def test_the_two_views_total_the_same(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="100.00", allocate=True)
    aging = cli("report", "aging")
    duty = cli("trader", "duty", "ACME")
    assert aging.code == 0
    assert duty.code == 0
    assert aging.payload is not None
    assert duty.payload is not None
    assert _cents(duty.payload["outstanding_total"]) == _cents(aging.payload["total_outstanding"])


def test_a_partial_payment_shows_in_both_views(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    before = cli("trader", "duty", "ACME")
    assert before.payload is not None
    make.payment(amount="100.00", allocate=True)
    after = cli("trader", "duty", "ACME")
    aging = cli("report", "aging")
    assert after.payload is not None
    assert aging.payload is not None
    paid = _cents(before.payload["outstanding_total"]) - _cents(after.payload["outstanding_total"])
    assert paid == 10000
    assert _cents(after.payload["outstanding_total"]) == _cents(aging.payload["total_outstanding"])
