"""The day's edges: a movement at 23:30 and a movement at 00:10 belong to different days.

A desk in Cairo is two hours ahead of UTC. The month window used to be cut in UTC, so the first two
hours of a month fell into the month before and the close counted a payment the day did not. These
cases pin both sides of midnight on the desk's calendar.
"""

from __future__ import annotations

from tests.scenario.desk import Desk, cents
from tests.scenario.seeding import open_the_facilities, seed_the_book

# 23:30 on 28 February in Cairo is 21:30 UTC; 00:10 on 1 March in Cairo is 22:10 UTC on the 28th.
LAST_MINUTE_OF_FEBRUARY = "2026-02-28T21:30:00Z"
FIRST_MINUTE_OF_MARCH = "2026-02-28T22:10:00Z"


def _receipt(desk: Desk, at: str, amount: str) -> None:
    desk.ok(
        "payment",
        "record",
        "--trader",
        "NILDELTA",
        "--amount",
        amount,
        "--received-at",
        at,
        "--method",
        "transfer",
        "--no-allocate",
    )


def test_the_last_minute_of_the_month_is_the_old_month(desk: Desk) -> None:
    seed_the_book(desk)
    open_the_facilities(desk)
    _receipt(desk, LAST_MINUTE_OF_FEBRUARY, "1200.00")
    february = desk.ok("report", "cash", "--month", "2026-02")
    march = desk.ok("report", "cash", "--month", "2026-03")
    assert cents(february["received"]["total"]) == 120000
    assert cents(march["received"]["total"]) == 0


def test_the_first_minute_of_the_month_is_the_new_month(desk: Desk) -> None:
    seed_the_book(desk)
    open_the_facilities(desk)
    _receipt(desk, FIRST_MINUTE_OF_MARCH, "950.00")
    february = desk.ok("report", "cash", "--month", "2026-02")
    march = desk.ok("report", "cash", "--month", "2026-03")
    assert cents(february["received"]["total"]) == 0
    assert cents(march["received"]["total"]) == 95000


def test_the_day_book_files_both_edges_on_their_own_day(desk: Desk) -> None:
    """The day book is the same question one day down, and it has the same edge."""
    seed_the_book(desk)
    open_the_facilities(desk)
    _receipt(desk, LAST_MINUTE_OF_FEBRUARY, "700.00")
    _receipt(desk, FIRST_MINUTE_OF_MARCH, "300.00")
    last_of_february = desk.ok("report", "day", "--day", "2026-02-28")
    first_of_march = desk.ok("report", "day", "--day", "2026-03-01")
    assert cents(last_of_february["collected"]["total"]) == 70000
    assert cents(first_of_march["collected"]["total"]) == 30000


def test_the_close_names_the_calendar_it_used(desk: Desk) -> None:
    seed_the_book(desk)
    close = desk.ok("report", "month-close", "--month", "2026-03")
    assert close["calendar"] == "Africa/Cairo"
    assert close["starts_at"] == "2026-02-28T22:00:00Z"


def test_both_edges_land_in_the_month_the_desk_would_file_them(desk: Desk) -> None:
    seed_the_book(desk)
    open_the_facilities(desk)
    _receipt(desk, LAST_MINUTE_OF_FEBRUARY, "1000.00")
    _receipt(desk, FIRST_MINUTE_OF_MARCH, "2000.00")
    february = desk.ok("report", "cash", "--month", "2026-02")
    march = desk.ok("report", "cash", "--month", "2026-03")
    assert february["received"]["count"] == 1
    assert march["received"]["count"] == 1
    assert cents(february["received"]["total"]) == 100000
    assert cents(march["received"]["total"]) == 200000
