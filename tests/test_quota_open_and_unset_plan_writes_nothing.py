"""Two small doors that write settings rather than records: opening a quota and unsetting a key.

Both are one row, which is exactly why a preview that wrote would be invisible to a reader. The
fingerprint sees it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult


def test_opening_a_quota_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    before = db_fingerprint(database)
    result = cli(
        "quota",
        "open",
        "--heading",
        "8471.30",
        "--limit",
        "100",
        "--rate",
        "0%",
        "--from",
        "2026-01-01",
        "--to",
        "2026-12-31",
        "--dry-run",
    )
    assert result.code == 0, result.text
    assert db_fingerprint(database) == before


def test_unsetting_a_key_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    cli("config", "set-write-off-limit", "50")
    before = db_fingerprint(database)
    result = cli("config", "unset", "assessment.tax_rate_bp", "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before
