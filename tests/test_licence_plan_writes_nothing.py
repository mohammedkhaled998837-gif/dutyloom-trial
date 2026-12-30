"""A licence is what lets a restricted heading through, so issuing one is previewed first.

Adding a licence and revoking one both change what the next lodgement accepts; the fingerprint says
the preview changed nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult

DOORS = (
    (
        "add",
        "--trader",
        "ACME",
        "--heading",
        "2202.10",
        "--authority",
        "FOOD-AUTH",
        "--reference",
        "LIC-88",
        "--from",
        "2026-01-01",
        "--to",
        "2026-12-31",
    ),
    ("revoke", "--licence", "LIC-9", "--reason", "authority withdrew it"),
)


@pytest.mark.parametrize("argv", DOORS, ids=lambda argv: argv[0])
def test_a_licence_plan_writes_nothing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    before = db_fingerprint(database)
    result = cli("licence", *argv, "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"licence {argv[0]} wrote while it planned"
