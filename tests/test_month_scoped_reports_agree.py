"""A month-scoped report finds the rows written in that month, and totals them the way the balance does.

Every one of these reports used to be written against the wall clock, so a write-off made during the
test landed in the machine's month and the report for the suite's month found nothing. The `pinned`
fixture puts the CLI on the suite's instant; the assertions then compare two views of the same month.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def test_a_write_off_in_the_month_is_in_the_month(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.write_off(lodged["declaration"], amount="5.00")
    report = cli("report", "write-offs", "--month", "2026-03")
    assert report.code == 0, report.text
    assert report.payload is not None
    assert report.payload["written_count"] == 1
    assert report.payload["written_off"] == "$5.00"


def test_the_month_report_and_the_balance_agree_on_what_was_abandoned(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.write_off(lodged["declaration"], amount="5.00")
    report = cli("report", "write-offs", "--month", "2026-03")
    balance = cli("trader", "balance", "ACME")
    assert report.payload is not None
    assert balance.payload is not None
    assert report.payload["written_off"] == balance.payload["written_off"]


def test_a_payment_in_the_month_is_in_the_month(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="10.00", allocate=True)
    cash = cli("report", "cash", "--month", "2026-03")
    assert cash.code == 0, cash.text
    assert cash.payload is not None
    assert cash.payload["received"]["total"] == "$10.00"
