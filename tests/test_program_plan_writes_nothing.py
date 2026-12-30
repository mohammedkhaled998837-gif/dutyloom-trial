"""A preference program is a rate the desk is entitled to, so issuing one is previewed.

Adding a program and moving it between states each change what the next assessment charges; the
fingerprint says the preview changed nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult


def _program(cli: Callable[..., CliResult]) -> str:
    added = cli(
        "program",
        "add",
        "--code",
        "PRG-1",
        "--name",
        "Euromed",
        "--agreement",
        "EU-TR",
        "--reduced-rate",
        "0%",
        "--origins",
        "DE,FR",
        "--valid-from",
        "2026-01-01",
        "--valid-to",
        "2026-12-31",
    )
    assert added.code == 0, added.text
    return "PRG-1"


@pytest.mark.parametrize(
    "argv",
    [
        ("extend", "--to", "2027-06-30"),
        ("activate",),
        ("deactivate",),
    ],
    ids=lambda argv: argv[0],
)
def test_a_program_move_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    code = _program(cli)
    before = db_fingerprint(database)
    result = cli("program", argv[0], code, *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"program {argv[0]} wrote while it planned"
