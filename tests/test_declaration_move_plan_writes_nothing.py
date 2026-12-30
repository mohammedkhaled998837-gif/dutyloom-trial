"""Every move a declaration can make has a plan, and the plan leaves the file untouched.

`plan_or_apply` runs the door's own call inside a savepoint, so the promise is the rollback: the
declaration is copied, split, discarded or duplicated and then the savepoint unwinds. If it did not,
a preview would quietly become a second declaration.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult

MOVES = (
    ("amend", "--declaration", "DECL-1", "--reason", "wrong heading"),
    ("discard", "--declaration", "DECL-1", "--reason", "started twice"),
    ("duplicate", "--declaration", "DECL-1", "--number", "DECL-8", "--shipment", "SHP-1"),
    ("split-line", "--declaration", "DECL-1", "--line", "1", "--quantity", "5"),
    ("duplicate-line", "--declaration", "DECL-1", "--line", "1", "--quantity", "2"),
)


@pytest.mark.parametrize(("argv"), MOVES, ids=lambda argv: argv[0])
def test_a_move_plan_writes_nothing(
    lodged: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    before = db_fingerprint(database)
    result = cli("declaration", *argv, "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"declaration {argv[0]} wrote while it planned"


def test_the_move_plan_and_the_move_agree(
    lodged: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    argv = (
        "declaration",
        "duplicate",
        "--declaration",
        "DECL-1",
        "--number",
        "DECL-7",
        "--shipment",
        "SHP-1",
    )
    before = db_fingerprint(database)
    planned = cli(*argv, "--dry-run")
    assert planned.code == 0, planned.text
    assert db_fingerprint(database) == before
    assert cli("declaration", "show", "--declaration", "DECL-7").code != 0
    written = cli(*argv)
    assert written.code == 0, written.text
    assert cli("declaration", "show", "--declaration", "DECL-7").code == 0
