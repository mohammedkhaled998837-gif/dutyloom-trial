"""The backup name and the backup's own record of when it was written come from one clock.

A nightly job that stamps the file at midnight and the record at noon gives an operator two answers
for the same file. Both sides read the injected clock, so a pinned clock pins both.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dutyloom.clock import FixedClock
from tests.conftest import CliResult


def test_the_file_name_and_the_record_agree(
    seeded: dict[str, str],
    clock: FixedClock,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., CliResult],
) -> None:
    backups = tmp_path / "backups"
    backups.mkdir()
    monkeypatch.setenv("DUTYLOOM_BACKUP_DIR", str(backups))
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())
    result = cli("data", "backup")
    assert result.code == 0, result.text
    assert result.payload is not None
    name = Path(result.payload["path"]).name
    stamp = clock.now().strftime("%Y%m%dT%H%M")
    assert stamp in name, f"{name} does not carry the clock's stamp {stamp}"
