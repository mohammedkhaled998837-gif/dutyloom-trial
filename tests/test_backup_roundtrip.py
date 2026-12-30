"""A backup the tool wrote is a backup the tool verifies, and the verify says it is whole.

The two doors are the one pair an operator trusts at three in the morning: writing the file and
checking it. A backup whose checksum the verifier rejects is not a backup.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from dutyloom.clock import FixedClock
from tests.conftest import CliResult


def test_a_written_backup_verifies(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    tmp_path: Path,
    cli: Callable[..., CliResult],
) -> None:
    target = tmp_path / "nightly.db"
    written = cli("data", "backup", str(target))
    assert written.code == 0, written.text
    assert target.exists()
    verified = cli("data", "verify", str(target))
    assert verified.code == 0, verified.text
    assert verified.payload is not None
