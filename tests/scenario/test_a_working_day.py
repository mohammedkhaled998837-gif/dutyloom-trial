"""One day at the desk, from the first lodgement to the close, in the order the desk does it.

This is not a unit test with a bigger name: it walks the day the way a broker walks it, and at the end
it asks whether the books close - every surface that reads the same fact reporting the same number.
"""

from __future__ import annotations

from tests.scenario.desk import Desk, cents
from tests.scenario.seeding import (
    open_the_facilities,
    seed_the_book,
    the_laptop_declaration,
    the_water_declaration,
)


def test_the_morning_is_on_the_book(desk: Desk) -> None:
    seed_the_book(desk)
    open_the_facilities(desk)
    traders = desk.ok("trader", "list")
    assert len(traders["rows"]) == 2
    tariff = desk.ok("tariff", "list")
    assert len(tariff["rows"]) == 2


def test_a_declaration_is_lodged_assessed_and_paid(desk: Desk) -> None:
    seed_the_book(desk)
    open_the_facilities(desk)
    number = the_laptop_declaration(desk)
    lodged = desk.ok("declaration", "lodge", "--declaration", number)
    assert lodged["declaration"]["number"] == number
    desk.ok("declaration", "assess", "--declaration", number)
    shown = desk.ok("declaration", "show", "--declaration", number)
    total = shown["rows"][0]["assessments"][0]["total"]
    paid = desk.ok(
        "payment",
        "record",
        "--trader",
        "NILDELTA",
        "--amount",
        total.lstrip("$").replace(",", ""),
        "--received-at",
        desk.instant.isoformat(),
        "--method",
        "transfer",
    )
    assert paid["payment"]["amount"] == total
    settled = desk.ok("declaration", "show", "--declaration", number)
    assert settled["rows"][0]["state"] == "paid"


def test_the_restricted_goods_need_the_licence_and_the_quota(desk: Desk) -> None:
    seed_the_book(desk)
    open_the_facilities(desk)
    number = the_water_declaration(desk)
    lodged = desk.ok("declaration", "lodge", "--declaration", number)
    assert lodged["declaration"]["number"] == number
    desk.ok("declaration", "assess", "--declaration", number)
    shown = desk.ok("declaration", "show", "--declaration", number)
    line = shown["rows"][0]["assessment_lines"][0]
    # The goods are inside a free quota, so the line is charged nothing - and the quota knows it.
    assert line["quota_id"] is not None
    assert cents(line["duty"]) == 0


def test_the_afternoon_collects_and_the_day_closes_on_the_same_numbers(desk: Desk) -> None:
    seed_the_book(desk)
    open_the_facilities(desk)
    laptops = the_laptop_declaration(desk)
    water = the_water_declaration(desk)
    for number in (laptops, water):
        desk.ok("declaration", "lodge", "--declaration", number)
        desk.ok("declaration", "assess", "--declaration", number)
    owed = desk.ok("trader", "duty", "NILDELTA")
    desk.at(14, 20)
    paid_in = desk.ok(
        "payment",
        "record",
        "--trader",
        "NILDELTA",
        "--amount",
        "5000.00",
        "--received-at",
        desk.instant.isoformat(),
        "--method",
        "transfer",
    )
    # What the charge took is what the receipt settled; the rest of the money is still held.
    settled = cents(paid_in["payment"]["amount"]) - cents(paid_in["unallocated"])
    after = desk.ok("trader", "duty", "NILDELTA")
    assert cents(owed["outstanding_total"]) - cents(after["outstanding_total"]) == settled
    assert cents(paid_in["unallocated"]) > 0

    aging = desk.ok("report", "aging")
    assert cents(aging["total_outstanding"]) == cents(after["outstanding_total"])

    cash = desk.ok("report", "cash", "--month", "2026-03")
    assert cents(cash["received"]["total"]) == 500000

    close = desk.ok("report", "month-close", "--month", "2026-03")
    assert cents(close["collected"]["total"]) == 500000
    assert cents(close["outstanding"]["total"]) == cents(aging["total_outstanding"])


def test_an_amendment_re_assesses_and_the_balance_follows(desk: Desk) -> None:
    seed_the_book(desk)
    open_the_facilities(desk)
    number = the_laptop_declaration(desk)
    desk.ok("declaration", "lodge", "--declaration", number)
    desk.ok("declaration", "assess", "--declaration", number)
    first_total = desk.ok("declaration", "show", "--declaration", number)["rows"][0]["assessments"][0][
        "total"
    ]
    desk.at(10, 15)
    desk.ok("declaration", "amend", "--declaration", number, "--reason", "quantity corrected on the invoice")
    desk.ok(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Spare batteries, shipped with the laptops",
        "--quantity",
        "60",
        "--unit-price",
        "48.00",
        "--origin",
        "DE",
    )
    # An amended declaration goes back to the desk's queue and is lodged and assessed again.
    desk.ok("declaration", "lodge", "--declaration", number)
    desk.ok("declaration", "assess", "--declaration", number)
    second = desk.ok("declaration", "show", "--declaration", number)["rows"][0]["assessments"][-1]["total"]
    assert cents(second) > cents(first_total)
    duty = desk.ok("trader", "duty", "NILDELTA")
    assert cents(duty["outstanding_total"]) == cents(second)


def test_a_refused_lodgement_leaves_nothing_behind(desk: Desk) -> None:
    seed_the_book(desk)
    number = "DECL-2603-003"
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
        "Sweetened water without a licence",
        "--quantity",
        "100",
        "--unit-price",
        "0.42",
        "--origin",
        "IT",
    )
    desk.refuses("declaration", "lodge", "--declaration", number)
    shown = desk.ok("declaration", "show", "--declaration", number)
    assert shown["rows"][0]["state"] == "draft"
    assert desk.ok("report", "aging")["rows"] == []
