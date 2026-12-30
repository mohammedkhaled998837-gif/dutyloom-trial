"""A setting is what the next assessment reads, so changing one has to be previewable.

The setters are the smallest writes in the tool and the easiest to fire by accident from a script;
each one is fingerprinted around its preview.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult

SETTINGS = (
    ("set-write-off-limit", "50"),
    ("set-page-size", "25"),
)


@pytest.mark.parametrize("argv", SETTINGS, ids=lambda argv: argv[0])
def test_a_setting_plan_writes_nothing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    before = db_fingerprint(database)
    result = cli("config", argv[0], argv[1], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"config {argv[0]} wrote while it planned"
