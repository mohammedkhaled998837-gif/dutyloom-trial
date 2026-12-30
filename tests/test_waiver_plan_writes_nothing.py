"""Interest runs while a balance is late, and a waiver stops it, so granting one is previewed.

Renewing a waiver and revoking one both change what the next statement charges; the fingerprint says
the preview changed nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult


@pytest.mark.parametrize(
    "argv",
    [
        ("renew-interest-waiver", "--until", "2026-09-30", "--reason", "dispute open"),
        ("revoke-interest-waiver", "--reason", "dispute settled"),
    ],
    ids=lambda argv: argv[0],
)
def test_a_waiver_move_plans_without_writing(
    lodged: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    cli(
        "declaration",
        "renew-interest-waiver",
        "--declaration",
        "DECL-1",
        "--until",
        "2026-08-31",
        "--reason",
        "dispute open",
    )
    before = db_fingerprint(database)
    result = cli("declaration", argv[0], "--declaration", "DECL-1", *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"declaration {argv[0]} wrote while it planned"
