"""Deciding a refund and paying it are the last two steps of money going back to a trader.

Both are fingerprinted around their preview, on a claim that exists because the declaration was
overpaid - the only state in which a refund claim is legal.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories


def _claim(make: Factories, cli: Callable[..., CliResult]) -> str:
    number = make.paid("DECL-5")
    shown = cli("declaration", "show", "--declaration", number)
    assert shown.payload is not None
    assessment = str(shown.payload["rows"][0]["assessments"][0]["id"])
    make.payment(amount="12.00", allocate=True)
    return make.refund_claim(assessment, amount="2.00")


@pytest.mark.parametrize(
    "argv",
    [
        ("refund-decide", "--approve"),
        ("refund-pay", "--reference", "TRX-9"),
    ],
    ids=lambda argv: argv[0],
)
def test_a_refund_step_plans_without_writing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    claim = _claim(make, cli)
    before = db_fingerprint(database)
    result = cli("payment", argv[0], "--claim", claim, *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"payment {argv[0]} wrote while it planned"
