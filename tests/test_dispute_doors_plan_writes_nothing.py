"""A dispute is the argument that stops a write-off, so its own doors are previewed too.

Opening one, adding a note and resolving it all change the argument's state; each is fingerprinted
around its preview.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories


@pytest.mark.parametrize(
    "argv",
    [
        ("note", "--text", "the invoice was for a different shipment"),
        ("resolve", "--reason", "heading was right after all"),
        ("close", "--reason", "withdrawn"),
    ],
    ids=lambda argv: argv[0],
)
def test_a_dispute_step_writes_nothing_on_a_dry_run(
    lodged: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv,
) -> None:
    dispute = make.dispute(lodged["declaration"])
    before = db_fingerprint(database)
    result = cli("dispute", argv[0], "--dispute", dispute, *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"dispute {argv[0]} wrote while it planned"
