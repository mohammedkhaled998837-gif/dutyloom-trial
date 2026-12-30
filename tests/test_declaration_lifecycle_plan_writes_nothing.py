"""Assessing, voiding, holding and releasing are the moves a desk makes under pressure.

Each one is a state change on a declaration, and each one can be looked at before it happens. The
fingerprint is the check, because a state change is a single row and a plan that wrote it would look
exactly like a plan that did not.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories

MOVES = (
    ("assess", "--declaration", "DECL-2"),
    ("void", "--declaration", "DECL-2", "--reason", "duplicate entry"),
    ("hold", "--declaration", "DECL-2", "--reason", "awaiting certificate"),
    ("release", "--declaration", "DECL-2"),
    ("clear", "--declaration", "DECL-2"),
)


@pytest.mark.parametrize("argv", MOVES, ids=lambda argv: argv[0])
def test_a_lifecycle_plan_writes_nothing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    make.lodged("DECL-2")
    before = db_fingerprint(database)
    result = cli("declaration", *argv, "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"declaration {argv[0]} wrote while it planned"
