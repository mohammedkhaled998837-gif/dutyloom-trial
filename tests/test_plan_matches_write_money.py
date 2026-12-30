"""The plan and the write report the same money, not just the same shape.

A preview that rounds differently, or allocates to a different charge, is worse than no preview: the
operator reads one number and the ledger records another. Both sides come out of the same savepoint,
so the amounts must match to the cent.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult

ARGV = (
    "payment",
    "record",
    "--trader",
    "ACME",
    "--amount",
    "10.00",
    "--received-at",
    "2026-03-02T10:00:00Z",
    "--method",
    "transfer",
)


def test_a_payment_plan_promises_the_amount_it_writes(
    lodged: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    planned = cli(*ARGV, "--dry-run")
    written = cli(*ARGV)
    assert planned.code == 0
    assert written.code == 0
    assert planned.payload is not None
    assert written.payload is not None
    assert planned.payload["payment"]["amount"] == written.payload["payment"]["amount"]
    assert planned.payload["unallocated"] == written.payload["unallocated"]
    assert planned.payload["allocations"] == written.payload["allocations"]


def test_a_payment_plan_promises_the_settlement_it_writes(
    lodged: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    planned = cli(*ARGV, "--dry-run")
    written = cli(*ARGV)
    assert planned.payload is not None
    assert written.payload is not None
    assert planned.payload["settled_declarations"] == written.payload["settled_declarations"]
