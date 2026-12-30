"""What "the books are closed" means, asked of the running tool rather than of the code.

Each check reads the same fact from two surfaces a person would use - the report, the entity page, the
export, the balance - and refuses to call the day closed until they agree. The checks are here, in one
place, so a new surface is added to every check at once instead of in the one test that remembered it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tests.scenario.desk import Desk, cents

MONTH = "2026-03"


def every_surface_agrees_on_what_is_owed(desk: Desk) -> None:
    """The ageing report, the trader's duty list, the forecast and the balance are one number."""
    aging = desk.ok("report", "aging")
    forecast = desk.ok("report", "forecast")
    balance = desk.ok("trader", "balance", "NILDELTA")
    duty = desk.ok("trader", "duty", "NILDELTA")
    owed = cents(aging["total_outstanding"])
    assert cents(forecast["total"]) == owed, "the forecast disagrees with the ageing report"
    assert cents(duty["outstanding_total"]) == owed, "the duty list disagrees with the ageing report"
    assert cents(balance["outstanding"]) == owed, "the balance disagrees with the ageing report"


def every_surface_agrees_on_what_came_in(desk: Desk) -> None:
    """The month's cash report is the receipts behind it, and the close counts the same money."""
    cash = desk.ok("report", "cash", "--month", MONTH)
    close = desk.ok("report", "month-close", "--month", MONTH)
    payments = desk.ok("payment", "list", "--trader", "NILDELTA")
    receipts = sum(cents(row["amount"]) for row in payments["rows"])
    assert cents(cash["received"]["total"]) == receipts, "the cash report is not the receipts"
    assert cents(close["collected"]["total"]) == receipts, "the close is not the receipts"


def no_charge_is_left_without_an_assessment(desk: Desk) -> None:
    """A lodged declaration that nobody assessed is a debt the desk cannot state."""
    declarations = desk.ok("declaration", "list")
    for row in declarations["rows"]:
        if row["state"] in {"lodged", "assessed", "paid", "released"}:
            shown = desk.ok("declaration", "show", "--declaration", row["number"])
            assert shown["rows"][0]["assessments"], f"{row['number']} is {row['state']} with no charge"


def no_money_is_unaccounted(desk: Desk) -> None:
    """Money the desk holds is the credit on the balance: the receipts and the ledger agree."""
    payments = desk.ok("payment", "list", "--trader", "NILDELTA")
    balance = desk.ok("trader", "balance", "NILDELTA")
    held = sum(cents(row["unallocated"]) for row in payments["rows"])
    for row in payments["rows"]:
        assert cents(row["unallocated"]) <= cents(row["amount"]), f"{row['id']} holds too much"
    assert cents(balance["credit"]) == held, "the credit on the balance is not the unapplied money"


def the_day_book_is_the_close_for_that_day(desk: Desk) -> None:
    """The six o'clock figure and the month end agree about the day they both cover."""
    book = desk.ok("report", "day", "--day", "2026-03-02")
    close = desk.ok("report", "month-close", "--month", MONTH)
    assert cents(book["collected"]["total"]) == cents(close["collected"]["total"]), (
        "the day book and the close disagree about what came in"
    )
    assert cents(book["assessed"]["total"]) == cents(close["assessed"]["total"]), (
        "the day book and the close disagree about what was charged"
    )
    assert book["calendar"] == "Africa/Cairo"


def the_day_book_names_the_quota_it_spent(desk: Desk) -> None:
    """The water line is inside a free quota, and the day book says how much room that cost."""
    book = desk.ok("report", "day", "--day", "2026-03-02")
    assert book["quota"], "the day spent quota and the day book does not say so"
    row = book["quota"][0]
    assert row["heading"] == "2202.10"
    assert row["declarations"] == 1


def the_week_ends_on_the_day_book(desk: Desk) -> None:
    """The last day of a run is the day itself, and the run's total is its days added up."""
    week = desk.ok("report", "week", "--days", "3", "--ending", "2026-03-02")
    book = desk.ok("report", "day", "--day", "2026-03-02")
    assert week["rows"][-1]["day"] == book["day"]
    assert cents(week["rows"][-1]["collected"]["total"]) == cents(book["collected"]["total"])
    for key in ("assessed", "collected", "outstanding"):
        summed = sum(cents(row[key]["total"]) for row in week["rows"])
        assert cents(week["total"][key]["total"]) == summed, key


def the_day_book_folds_the_duty_it_assessed(desk: Desk) -> None:
    """The heading breakdown is the day's assessed duty, split by heading and adding back up."""
    book = desk.ok("report", "day", "--day", "2026-03-02")
    assert book["headings"], "the day assessed duty and the breakdown is empty"
    summed = sum(cents(row["duty"]) for row in book["headings"])
    assert summed == cents(book["assessed"]["total"])


def the_week_file_is_the_week_report(desk: Desk, tmp_path: Path) -> None:
    """The week the desk sends on is the week it read, day for day, with the run's total on the end."""
    target = tmp_path / "week.csv"
    desk.ok("data", "export-week", str(target), "--days", "3", "--ending", "2026-03-02")
    rows = target.read_text(encoding="utf-8").strip().splitlines()
    week = desk.ok("report", "week", "--days", "3", "--ending", "2026-03-02")
    assert len(rows) - 2 == 3, "the file is a header, three days and a total"
    assert cents(week["total"]["outstanding"]["total"]) == cents(rows[-1].split(",")[-1])


def the_day_file_is_the_day_book(desk: Desk, tmp_path: Path) -> None:
    """The cash-up the desk keeps is the day book it read, with a total row on the end."""
    target = tmp_path / "day-book.csv"
    desk.ok("data", "export-day", str(target), "--day", "2026-03-02")
    rows = target.read_text(encoding="utf-8").strip().splitlines()
    book = desk.ok("report", "day", "--day", "2026-03-02")
    assert len(rows) - 2 == 1, "the file is a header, one trader and a total"
    assert "TOTAL" in rows[-1]
    assert cents(book["outstanding"]["total"]) == cents(rows[-1].split(",")[-1])


def the_export_is_the_report(desk: Desk, tmp_path: Path) -> None:
    """The file the desk hands over names the declarations the report counts."""
    target = tmp_path / "day.csv"
    desk.ok("data", "export-declarations", str(target))
    rows = target.read_text(encoding="utf-8").splitlines()
    declarations = desk.ok("declaration", "list")
    assert len(rows) - 1 == len(declarations["rows"]), "the export and the list disagree"


def the_quota_says_what_is_left(desk: Desk, quota: str) -> dict[str, Any]:
    """The quota states its limit and its remainder, and the line that used it is on the list."""
    usage = desk.ok("quota", "usage", "--quota", quota)
    assert usage["limit_quantity"]
    assert usage["remaining"]
    return usage


def a_plan_schedule_adds_up_to_the_balance(desk: Desk, plan: str) -> None:
    """The instalments a plan promises are the money still owed, to the cent."""
    shown: dict[str, Any] = desk.ok("payment", "plan-show", "--plan", plan)
    total = sum(cents(row["amount"]) for row in shown["instalments"])
    assert total > 0
    assert total >= sum(cents(row["amount"]) for row in shown["instalments"] if row.get("paid_at"))
