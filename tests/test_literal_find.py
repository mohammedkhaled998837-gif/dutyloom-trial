"""Find uses a literal substring even when the text has a meaning in SQL LIKE."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


@pytest.mark.parametrize(("needle", "decoy"), [("50%", "500"), ("A_1", "AX1"), (r"A\1", "A1")])
def test_find_only_literal_matches(
    pinned: FixedClock, cli: Callable[..., CliResult], make: Factories, needle: str, decoy: str
) -> None:
    literal = f"prefix {needle} suffix"
    other = f"prefix {decoy} suffix"
    trader = make.trader(name=literal)
    make.trader(name=other)
    declaration = make.declaration()
    make.line(declaration, description=literal)
    make.line(make.declaration(notes=other), description=other)
    licence = make.licence(authority=literal)
    make.licence(authority=other)
    make.payment(reference=literal)
    make.payment(reference=other)

    for command, key, expected in [
        (("trader", "find"), "trader", trader),
        (("declaration", "find"), "declaration", declaration),
        (("licence", "find"), "licence", licence),
        (("payment", "find", "--reference"), "reference", literal),
    ]:
        result = cli(*command, needle)
        assert result.code == 0, result.text
        assert result.payload["found"] == 1, result.text
        assert [row[key] for row in result.rows()] == [expected]
        if key == "declaration":
            assert result.first()["matched"] == ["line"]
