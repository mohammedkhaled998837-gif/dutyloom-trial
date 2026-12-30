"""The day book and the month close count the same day, and the ageing report is where it ends.

The day book is the figure read at six in the evening; the month close is the figure signed at the
month end. A day that is counted in one and not the other is a day the desk cannot reconcile, so the
two are asked about the same work and compared.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def test_the_day_book_counts_the_day(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="250.00", allocate=True)
    book = cli("report", "day", "--day", "2026-03-02")
    assert book.code == 0, book.text
    assert book.payload is not None
    assert book.payload["lodged"]["count"] == 1
    assert book.payload["assessed"]["count"] == 1
    assert _cents(book.payload["collected"]["total"]) == 25000


def test_the_day_book_and_the_month_close_agree(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="120.00", allocate=True)
    book = cli("report", "day", "--day", "2026-03-02")
    close = cli("report", "month-close", "--month", "2026-03")
    assert book.payload is not None
    assert close.payload is not None
    assert _cents(book.payload["collected"]["total"]) == _cents(close.payload["collected"]["total"])
    assert _cents(book.payload["assessed"]["total"]) == _cents(close.payload["assessed"]["total"])


def test_the_day_book_names_the_calendar_it_used(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    book = cli("report", "day", "--day", "2026-03-02")
    assert book.payload is not None
    assert book.payload["day"] == "2026-03-02"
    assert book.payload["calendar"] == "UTC"


def test_a_day_before_anything_happened_is_empty(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    book = cli("report", "day", "--day", "2026-01-05")
    assert book.code == 0, book.text
    assert book.payload is not None
    assert book.payload["lodged"]["count"] == 0
    assert book.payload["collected"]["count"] == 0


def test_the_day_defaults_to_the_desks_today(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    book = cli("report", "day")
    assert book.code == 0, book.text
    assert book.payload is not None
    assert book.payload["day"] == "2026-03-02"
    assert isinstance(pinned, FixedClock)
