"""Renewing a bond and refunding a credit are money doors, and a plan on either must move nothing.

A renewal writes a new facility and closes the old one; a credit refund writes a negative receipt.
Both are checked by fingerprint, because both are the kind of row an operator reads a month later.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


def test_a_bond_renewal_plans_without_writing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    reference = make.bond()
    before = db_fingerprint(database)
    result = cli(
        "bond",
        "renew",
        "--bond",
        reference,
        "--reference",
        "BND-NEXT",
        "--valid-until",
        "2027-12-31T00:00:00Z",
        "--dry-run",
    )
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before


def test_a_credit_refund_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    before = db_fingerprint(database)
    result = cli(
        "payment",
        "credit-refund",
        "--trader",
        "ACME",
        "--amount",
        "5.00",
        "--reason",
        "overpaid duty",
        "--received-at",
        "2026-03-02T10:00:00Z",
        "--dry-run",
    )
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before
