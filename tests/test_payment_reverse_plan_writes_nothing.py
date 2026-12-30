"""Reversing a payment takes money back off the charges it settled, so it is previewed.

A bounced cheque is recorded, not erased: the reversal writes new rows and re-opens the declaration it
had settled. The preview must leave all of that alone.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


def test_reversing_a_payment_plans_without_writing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    make.paid("DECL-5")
    payments = cli("payment", "list", "--trader", "ACME")
    assert payments.payload is not None
    payment = str(payments.payload["rows"][0]["id"])
    before = db_fingerprint(database)
    result = cli("payment", "reverse", "--payment", payment, "--reason", "cheque returned", "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before
