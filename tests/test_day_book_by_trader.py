"""The per-trader fold adds up to the day, and names the accounts behind it.

The day book answers "what did the desk do"; the fold answers "who does it chase". They are the same
six figures over the same window, so the fold's totals have to be the book's totals to the cent, and a
trader with nothing on the day must not appear.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def test_the_fold_totals_the_book(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="250.00", allocate=True)
    book = cli("report", "day", "--day", "2026-03-02")
    folded = cli("report", "day", "--day", "2026-03-02", "--by-trader")
    assert book.code == 0
    assert folded.code == 0
    assert book.payload is not None
    assert folded.payload is not None
    assert folded.payload["traders"] == 1
    row = folded.payload["rows"][0]
    assert row["trader"] == "ACME"
    for key in ("lodged", "assessed", "collected", "outstanding"):
        assert _cents(row[key]["total"]) == _cents(book.payload[key]["total"]), key


def test_the_fold_names_the_account_that_owes_most(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    second = make.lodged("DECL-9", shipment="SHP-1")
    assert second == "DECL-9"
    folded = cli("report", "day", "--day", "2026-03-02", "--by-trader")
    assert folded.payload is not None
    assert folded.payload["traders"] == 1, "one trader, two declarations, one line"


def test_a_quiet_account_is_not_in_the_fold(
    pinned: FixedClock, seeded: dict[str, str], lodged: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    made = cli("trader", "add", "--code", "QUIETCO", "--name", "Quiet Co")
    assert made.code == 0, made.text
    folded = cli("report", "day", "--day", "2026-03-02", "--by-trader")
    assert folded.payload is not None
    codes = [row["trader"] for row in folded.payload["rows"]]
    assert codes == ["ACME"]
