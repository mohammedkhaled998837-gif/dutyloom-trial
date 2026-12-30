"""A drawback claim walks from draft to paid, and every step can be looked at first.

The claim is the trader's money coming back, so a preview that moved the claim a step forward would
be the most expensive kind of mistake. Each door is fingerprinted around its `--dry-run`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories


def _claim(make: Factories, cli: Callable[..., CliResult]) -> str:
    """A claim on a declaration whose duty was actually paid, which is when it comes back."""
    number = make.paid("DECL-5")
    shown = cli("declaration", "show", "--declaration", number)
    assert shown.payload is not None
    assessment = str(shown.payload["rows"][0]["assessments"][0]["id"])
    assert cli("config", "set-drawback", "--rate", "50%", "--window-days", "90").code == 0
    opened = cli("drawback", "open", "--assessment", assessment, "--export-reference", "EXP-1")
    assert opened.code == 0, opened.text
    listed = cli("drawback", "list")
    assert listed.payload is not None
    return str(listed.payload["rows"][0]["id"])


@pytest.mark.parametrize(
    "argv",
    [
        ("submit",),
        ("amend", "--export-reference", "EXP-2"),
        ("withdraw",),
        ("approve",),
        ("reject",),
        ("pay",),
    ],
    ids=lambda argv: argv[0],
)
def test_a_drawback_step_writes_nothing_on_a_dry_run(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv,
) -> None:
    claim = _claim(make, cli)
    before = db_fingerprint(database)
    result = cli("drawback", argv[0], "--claim", claim, *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"drawback {argv[0]} wrote while it planned"
