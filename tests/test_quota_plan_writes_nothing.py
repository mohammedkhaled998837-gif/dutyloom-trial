"""A quota is a limited permission to import, and every move on it can be looked at first.

Opening, extending, releasing, reopening and closing a quota each change what the next lodgement may
consume; the fingerprint says the preview changed nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult


def _quota(cli: Callable[..., CliResult]) -> str:
    opened = cli(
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
    )
    assert opened.code == 0, opened.text
    assert opened.payload is not None
    return str(opened.payload["quota"])


@pytest.mark.parametrize(
    "argv",
    [
        ("extend", "--to", "2027-06-30"),
        ("release", "--quantity", "5", "--reason", "allocation cancelled"),
        ("reopen", "--reason", "allocation came back"),
        ("close",),
    ],
    ids=lambda argv: argv[0],
)
def test_a_quota_move_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    quota = _quota(cli)
    before = db_fingerprint(database)
    result = cli("quota", argv[0], *argv[1:], "--quota", quota, "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"quota {argv[0]} wrote while it planned"
