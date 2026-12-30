"""The day book says which heading the day's duty was charged against, and it adds up.

A lodgement that came out higher than the quote is nearly always one heading: the restricted line, the
one without a quota, the one whose rate moved. The fold answers that, and its duty has to be the duty
the day assessed, or the desk is reading a breakdown of a different number.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def _line(
    cli: Callable[..., CliResult],
    number: str,
    heading: str,
    quantity: str,
    price: str,
    licence: str | None = None,
) -> None:
    created = cli(
        "declaration",
        "create",
        "--number",
        number,
        "--shipment",
        "SHP-1",
        "--currency",
        "EUR",
        "--freight",
        "0",
        "--insurance",
        "0",
    )
    assert created.code == 0, created.text
    args = [
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        heading,
        "--description",
        "Goods",
        "--quantity",
        quantity,
        "--unit-price",
        price,
        "--origin",
        "DE",
    ]
    if licence is not None:
        args += ["--licence", licence]
    added = cli(*args)
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", number).code == 0
    assert cli("declaration", "assess", "--declaration", number).code == 0


def test_the_day_book_folds_the_duty_by_heading(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    _line(cli, "DECL-H1", "8471.30", "10", "900")
    book = cli("report", "day", "--day", "2026-03-02")
    assert book.code == 0, book.text
    assert book.payload is not None
    rows = book.payload["headings"]
    assert [row["heading"] for row in rows] == ["8471.30"]
    assert rows[0]["declarations"] == 1
    assert _cents(rows[0]["duty"]) == _cents(book.payload["assessed"]["total"])


def test_two_headings_are_two_lines_and_the_sum_is_the_day(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    _line(cli, "DECL-H2", "8471.30", "10", "900")
    _line(cli, "DECL-H3", "2202.10", "4000", "0.42", licence="LIC-9")
    book = cli("report", "day", "--day", "2026-03-02")
    assert book.payload is not None
    rows = book.payload["headings"]
    assert {row["heading"] for row in rows} == {"8471.30", "2202.10"}
    assert sum(_cents(row["duty"]) for row in rows) == _cents(book.payload["assessed"]["total"])


def test_a_day_with_nothing_on_it_folds_to_nothing(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    book = cli("report", "day", "--day", "2026-01-05")
    assert book.payload is not None
    assert book.payload["headings"] == []
