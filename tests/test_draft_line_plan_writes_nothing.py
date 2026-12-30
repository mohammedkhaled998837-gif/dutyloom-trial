"""A draft declaration's lines are edited most often, so their plans are the ones a broker leans on.

Adding a line, copying one and splitting one all write rows on a declaration that is still open. Each
is fingerprinted around its preview, on a draft rather than a lodged declaration, because that is
where the doors are actually used.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories

LINES = (
    (
        "add-line",
        "--declaration",
        "DECL-2",
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "2",
        "--unit-price",
        "900",
        "--origin",
        "DE",
    ),
    ("duplicate-line", "--declaration", "DECL-2", "--line", "1", "--quantity", "2"),
    ("split-line", "--declaration", "DECL-2", "--line", "1", "--quantity", "1"),
)


@pytest.mark.parametrize("argv", LINES, ids=lambda argv: argv[0])
def test_a_line_plan_writes_nothing(
    seeded: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    make.declaration("DECL-2")
    make.line("DECL-2", heading="8471.30", quantity="4", unit_price="900")
    before = db_fingerprint(database)
    result = cli("declaration", *argv, "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"declaration {argv[0]} wrote while it planned"
