"""An exchange rate is what every foreign invoice is converted at, so recording one is previewed.

A rate that landed on a preview would silently change the duty on every assessment made after it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult


def test_recording_a_rate_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    before = db_fingerprint(database)
    result = cli(
        "fx",
        "record",
        "--currency",
        "USD",
        "--rate",
        "1.25",
        "--effective-from",
        "2026-02-01T00:00:00Z",
        "--dry-run",
    )
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before


def test_the_rate_list_is_unchanged_by_a_preview(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    listed = cli("fx", "list", "--currency", "USD")
    assert listed.code == 0
    before = db_fingerprint(database)
    cli(
        "fx",
        "record",
        "--currency",
        "USD",
        "--rate",
        "1.25",
        "--effective-from",
        "2026-02-01T00:00:00Z",
        "--dry-run",
    )
    assert db_fingerprint(database) == before
    assert cli("fx", "list", "--currency", "USD").payload == listed.payload
