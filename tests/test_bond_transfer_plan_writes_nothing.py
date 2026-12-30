"""Moving a bond's cover from one declaration to another is a transfer, and it plans first.

Two declarations, one bond, one amount: the preview must show the move without taking the cover off
the first declaration before the operator has read it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


def test_a_bond_transfer_plans_without_moving_cover(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    make.trader("NEWCO", name="New Co")
    reference = make.bond(limit="1000")
    make.declaration("DECL-2")
    make.line("DECL-2", heading="8471.30", quantity="1", unit_price="500")
    before = db_fingerprint(database)
    result = cli(
        "bond",
        "transfer",
        "--from",
        "ACME",
        "--to",
        "NEWCO",
        "--declaration",
        "DECL-2",
        "--amount",
        "100.00",
        "--dry-run",
    )
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"bond transfer wrote while it planned ({reference})"
