"""Extending and renewing a licence keeps a restricted heading importable, so both are previewed.

The two doors write a new validity window over the old one; the fingerprint says the preview left the
window the next lodgement reads where it was.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult


@pytest.mark.parametrize(
    "argv",
    [
        ("extend", "--to", "2027-06-30"),
        ("renew", "--reference", "LIC-99", "--from", "2027-01-01", "--to", "2027-12-31"),
    ],
    ids=lambda argv: argv[0],
)
def test_a_licence_window_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    licences = cli("licence", "list")
    assert licences.payload is not None
    licence = str(licences.payload["rows"][0]["id"])
    before = db_fingerprint(database)
    result = cli("licence", argv[0], "--licence", licence, *argv[1:], "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"licence {argv[0]} wrote while it planned"
