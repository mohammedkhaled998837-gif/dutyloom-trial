"""Closing a bond facility is the move that stops new cover, and it is previewed like the rest.

`bond close` takes the reference positionally and a reason; the fingerprint says the preview left the
facility open.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


def test_closing_a_bond_plans_without_writing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    reference = make.bond()
    before = db_fingerprint(database)
    result = cli("bond", "close", reference, "--reason", "facility lapsed", "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before
