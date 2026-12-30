"""A week is seven days, and the week's total is those seven added up.

The desk reads a week to answer "which day was slow", so the run keeps the days apart and still gives
one figure for the run. A week that does not add up to its own days is worse than no week at all: it
is a second opinion about the same money.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def test_the_run_is_one_row_per_day(
    pinned: FixedClock, seeded: dict[str, str], lodged: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    week = cli("report", "week", "--days", "7", "--ending", "2026-03-02")
    assert week.code == 0, week.text
    assert week.payload is not None
    assert week.payload["days"] == 7
    days = [row["day"] for row in week.payload["rows"]]
    assert days == [
        "2026-02-24",
        "2026-02-25",
        "2026-02-26",
        "2026-02-27",
        "2026-02-28",
        "2026-03-01",
        "2026-03-02",
    ]


def test_the_run_total_is_the_sum_of_its_days(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="250.00", allocate=True)
    week = cli("report", "week", "--days", "7", "--ending", "2026-03-02")
    assert week.payload is not None
    total = week.payload["total"]
    for key in ("assessed", "collected", "outstanding"):
        summed = sum(_cents(row[key]["total"]) for row in week.payload["rows"])
        assert _cents(total[key]["total"]) == summed, key


def test_the_last_day_of_the_run_is_the_day_book(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="120.00", allocate=True)
    week = cli("report", "week", "--days", "3", "--ending", "2026-03-02")
    day = cli("report", "day", "--day", "2026-03-02")
    assert week.payload is not None
    assert day.payload is not None
    last = week.payload["rows"][-1]
    assert last["day"] == "2026-03-02"
    assert _cents(last["collected"]["total"]) == _cents(day.payload["collected"]["total"])
    assert _cents(last["outstanding"]["total"]) == _cents(day.payload["outstanding"]["total"])


def test_the_run_says_which_calendar_it_used(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    week = cli("report", "week", "--days", "2", "--ending", "2026-03-02")
    assert week.payload is not None
    assert week.payload["calendar"] == "UTC"
    assert week.payload["day"] == "2026-03-02"
