"""The doors that rearrange a payment plan are the ones most likely to write on a preview.

Shifting a date, moving an instalment, changing its amount and replacing the whole schedule all edit
rows in place. Each one is fingerprinted around its `--dry-run`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories


@pytest.mark.parametrize(
    "argv",
    [
        ("plan-cancel", "--reason", "trader paid in full"),
        ("plan-shift", "--days", "7", "--reason", "customs holiday"),
        ("plan-move", "--instalment", "1", "--due-on", "2026-05-01", "--reason", "agreed"),
        ("plan-amend", "--instalment", "1", "--amount", "5.00", "--reason", "agreed"),
        ("plan-replace", "--instalments", "2", "--first-due", "2026-05-01", "--reason", "agreed"),
    ],
    ids=lambda argv: argv[0],
)
def test_a_plan_edit_writes_nothing_on_a_dry_run(
    lodged: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    plan = make.plan(lodged["assessment_id"])
    before = db_fingerprint(database)
    result = cli("payment", argv[0], "--plan", plan, *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"payment {argv[0]} wrote while it planned"
