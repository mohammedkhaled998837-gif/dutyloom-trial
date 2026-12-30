"""Planning the same thing twice answers the same and moves nothing, twice.

A broker who presses the preview again before committing should not see the numbers drift, and the
second look must not be the thing that finally writes the row.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult

ARGV = (
    "declaration",
    "duplicate",
    "--declaration",
    "DECL-1",
    "--number",
    "DECL-4",
    "--shipment",
    "SHP-1",
)


def test_two_previews_of_one_copy_agree(
    lodged: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    before = db_fingerprint(database)
    first = cli(*ARGV, "--dry-run")
    second = cli(*ARGV, "--dry-run")
    assert first.code == 0
    assert second.code == 0
    assert first.payload is not None
    assert second.payload is not None
    assert first.payload["rows"][0]["number"] == second.payload["rows"][0]["number"]
    assert first.payload["rows"][0]["freight"] == second.payload["rows"][0]["freight"]
    assert first.payload["rows"][0]["currency"] == second.payload["rows"][0]["currency"]
    assert db_fingerprint(database) == before
    assert cli("declaration", "show", "--declaration", "DECL-4").code != 0
