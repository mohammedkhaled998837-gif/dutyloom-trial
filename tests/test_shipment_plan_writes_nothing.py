"""A shipment's life is a series of moves, and each one can be looked at before it happens.

Arriving, rescheduling, cancelling, closing and reopening all go through the same plan helper, so the
same fingerprint check answers for all five.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult

MOVES = (
    ("arrive",),
    ("reschedule", "--arrival", "2026-03-05T09:00:00Z"),
    ("cancel", "--reason", "carrier cancelled"),
    ("close",),
    ("reopen", "--reason", "docs arrived late"),
)


@pytest.mark.parametrize(("argv"), MOVES, ids=lambda argv: argv[0])
def test_a_shipment_plan_writes_nothing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    before = db_fingerprint(database)
    result = cli("shipment", argv[0], "SHP-1", *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"shipment {argv[0]} wrote while it planned"
