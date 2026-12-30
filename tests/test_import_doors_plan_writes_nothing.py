"""Every import door promises to leave the file untouched if it stops; a preview has to keep that.

Three of the four import doors take a CSV the broker chose. Each preview is fingerprinted, so an
import that wrote half a file and unwound the rows would still be caught by the audit and sequence
tables it left behind.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories

DOCUMENTS = "declaration,kind,reference\nDECL-2,invoice,INV-9\n"
DECLARATIONS = "number,shipment,currency,freight,insurance\nDECL-9,SHP-1,EUR,100,20\n"
PAYMENTS = "trader,amount,received_at,method,reference\nACME,100.00,2026-03-02T10:00:00Z,transfer,TRX-1\n"


@pytest.mark.parametrize(
    ("door", "body"),
    [
        ("import-documents", DOCUMENTS),
        ("import-declarations", DECLARATIONS),
        ("import-payments", PAYMENTS),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_an_import_plan_writes_nothing(
    seeded: dict[str, str],
    make: Factories,
    tmp_path: Path,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    door,
    body,
) -> None:
    make.declaration("DECL-2")
    source = tmp_path / f"{door}.csv"
    source.write_text(body, encoding="utf-8")
    before = db_fingerprint(database)
    result = cli("data", door, str(source), "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"data {door} wrote while it planned"
