"""Taking money off a charge is the door most worth previewing, and it has to be reversible to look at.

Un-applying an allocation and paying a refund claim both move money between the ledger's rows. Each is
fingerprinted around its preview.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories


def _overpaid(make: Factories, cli: Callable[..., CliResult]) -> tuple[str, str]:
    """A paid declaration with a little extra money on it, and the payment that carried it."""
    number = make.paid("DECL-5")
    shown = cli("declaration", "show", "--declaration", number)
    assert shown.payload is not None
    assessment = str(shown.payload["rows"][0]["assessments"][0]["id"])
    payment = make.payment(amount="12.00", allocate=True)
    return assessment, payment


@pytest.mark.parametrize(
    "argv",
    [
        ("refund-open", "--amount", "2.00", "--reason", "overpaid duty"),
    ],
    ids=lambda argv: argv[0],
)
def test_a_refund_claim_plan_writes_nothing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    assessment, _payment = _overpaid(make, cli)
    before = db_fingerprint(database)
    result = cli("payment", argv[0], "--assessment", assessment, *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"payment {argv[0]} wrote while it planned"


def test_an_unapplied_allocation_plan_writes_nothing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    assessment, payment = _overpaid(make, cli)
    before = db_fingerprint(database)
    result = cli(
        "payment",
        "unapply",
        "--payment",
        payment,
        "--assessment",
        assessment,
        "--amount",
        "1.00",
        "--dry-run",
    )
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before
