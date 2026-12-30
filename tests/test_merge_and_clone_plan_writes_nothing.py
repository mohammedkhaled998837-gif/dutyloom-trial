"""Merging one declaration into another and cloning a whole one are the largest moves the tool makes.

Both copy or re-point every line, so a preview that wrote would leave a half-merged declaration behind
that only a careful reader would notice. The fingerprint is what notices.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


def test_merging_plans_without_writing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    make.lodged("DECL-2")
    make.lodged("DECL-3")
    before = db_fingerprint(database)
    result = cli(
        "declaration",
        "merge",
        "DECL-3",
        "--into",
        "DECL-2",
        "--reason",
        "same shipment split by mistake",
        "--dry-run",
    )
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before


def test_cloning_plans_without_writing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    make.lodged("DECL-2")
    before = db_fingerprint(database)
    result = cli("declaration", "clone", "DECL-2", "--number", "DECL-4", "--shipment", "SHP-1", "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before
