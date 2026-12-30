"""A trader record decides who may owe money, so every change to one is previewed.

Adding a trader, renaming one, setting a credit limit, holding and releasing all change what the next
lodgement is allowed to do. Each is fingerprinted around its preview.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult


def test_adding_a_trader_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    before = db_fingerprint(database)
    result = cli("trader", "add", "--code", "NEWCO", "--name", "New Co", "--dry-run")
    assert result.code == 0, result.text
    assert db_fingerprint(database) == before


@pytest.mark.parametrize(
    "argv",
    [
        ("update", "ACME", "--name", "Acme Imports (renamed)"),
        ("credit-limit", "ACME", "--limit", "5000", "--reason", "annual review"),
        ("hold", "ACME", "--reason", "cheque returned"),
        ("release", "ACME"),
    ],
    ids=lambda argv: argv[0],
)
def test_a_trader_move_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    before = db_fingerprint(database)
    result = cli("trader", *argv, "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"trader {argv[0]} wrote while it planned"
