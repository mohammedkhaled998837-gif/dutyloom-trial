"""The end of the day: the scenario walks a full book and then asks whether it closes.

This is the part that makes the scenario a product test rather than a sequence of commands. A day
whose reports disagree with its own entity pages is a day the desk cannot sign off, whatever each
command answered on its own.
"""

from __future__ import annotations

from pathlib import Path

from tests.scenario import checks
from tests.scenario.desk import Desk, cents
from tests.scenario.seeding import (
    open_the_facilities,
    seed_the_book,
    the_laptop_declaration,
    the_water_declaration,
)


def _a_day_of_work(desk: Desk) -> dict[str, str]:
    seed_the_book(desk)
    facilities = open_the_facilities(desk)
    laptops = the_laptop_declaration(desk)
    water = the_water_declaration(desk)
    for number in (laptops, water):
        desk.ok("declaration", "lodge", "--declaration", number)
        desk.ok("declaration", "assess", "--declaration", number)
    desk.at(13, 40)
    desk.ok(
        "payment",
        "record",
        "--trader",
        "NILDELTA",
        "--amount",
        "4000.00",
        "--received-at",
        desk.instant.isoformat(),
        "--method",
        "transfer",
    )
    desk.at(16, 10)
    desk.ok(
        "payment",
        "record",
        "--trader",
        "NILDELTA",
        "--amount",
        "2500.00",
        "--received-at",
        desk.instant.isoformat(),
        "--method",
        "cheque",
        "--reference",
        "CHQ-88213",
    )
    return {"laptops": laptops, "water": water, "quota": facilities["quota"]["quota"]}


def test_the_books_close_on_a_full_day(desk: Desk, tmp_path: Path) -> None:
    numbers = _a_day_of_work(desk)
    checks.every_surface_agrees_on_what_is_owed(desk)
    checks.every_surface_agrees_on_what_came_in(desk)
    checks.no_charge_is_left_without_an_assessment(desk)
    checks.no_money_is_unaccounted(desk)
    checks.the_day_book_is_the_close_for_that_day(desk)
    checks.the_day_book_names_the_quota_it_spent(desk)
    checks.the_week_ends_on_the_day_book(desk)
    checks.the_day_book_folds_the_duty_it_assessed(desk)
    checks.the_week_file_is_the_week_report(desk, tmp_path)
    checks.the_day_file_is_the_day_book(desk, tmp_path)
    checks.the_export_is_the_report(desk, tmp_path)
    checks.the_quota_says_what_is_left(desk, numbers["quota"])


def test_the_quota_is_consumed_by_the_line_that_used_it(desk: Desk) -> None:
    """A restricted line takes quota, and the quota says so: a consumption with no line is a leak."""
    numbers = _a_day_of_work(desk)
    usage = checks.the_quota_says_what_is_left(desk, numbers["quota"])
    assert usage["consumed_by_listed"] != "0", "the restricted line consumed no quota"


def test_the_close_is_the_same_before_and_after_a_report(desk: Desk) -> None:
    """Reading a report must not move the book: a close asked twice answers the same."""
    _a_day_of_work(desk)
    first = desk.ok("report", "month-close", "--month", "2026-03")
    desk.ok("report", "aging")
    desk.ok("report", "cash", "--month", "2026-03")
    second = desk.ok("report", "month-close", "--month", "2026-03")
    for key in ("assessed", "collected", "outstanding", "reversed"):
        assert cents(first[key]["total"]) == cents(second[key]["total"]), key


def test_the_day_that_was_refused_is_not_in_the_close(desk: Desk) -> None:
    """A lodgement the desk refused is a draft: it is not a charge, and the close does not count it."""
    _a_day_of_work(desk)
    before = desk.ok("report", "month-close", "--month", "2026-03")
    number = "DECL-2603-004"
    desk.ok(
        "declaration",
        "create",
        "--number",
        number,
        "--shipment",
        "SHP-2602",
        "--currency",
        "EUR",
        "--freight",
        "0",
        "--insurance",
        "0",
    )
    desk.ok(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "2202.10",
        "--description",
        "Water without the licence",
        "--quantity",
        "500",
        "--unit-price",
        "0.42",
        "--origin",
        "IT",
    )
    desk.refuses("declaration", "lodge", "--declaration", number)
    after = desk.ok("report", "month-close", "--month", "2026-03")
    assert cents(after["assessed"]["total"]) == cents(before["assessed"]["total"])
    assert cents(after["outstanding"]["total"]) == cents(before["outstanding"]["total"])
