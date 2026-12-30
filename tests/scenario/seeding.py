"""The morning's paperwork: real traders, real headings, real money.

The numbers are the kind a desk actually sees - a container of laptops at 42,500 EUR, a pallet of
sweetened water charged per litre - because a scenario built on 1, 2 and 3 tests the arithmetic of
toy data and proves nothing about a working day.
"""

from __future__ import annotations

from typing import Any

from tests.scenario.desk import Desk

# What the desk has on the book before the first lodgement of the day.
TRADERS = (
    ("NILDELTA", "Nile Delta Trading", "200-455-981"),
    ("ALEXAGRI", "Alexandria Agri Exports", "200-771-330"),
)
HEADINGS = (
    (
        "8471.30",
        "Portable automatic data processing machines",
        "pcs",
        "ad_valorem",
        "8%",
        (),
    ),
    (
        "2202.10",
        "Waters, sweetened, in immediate packings",
        "l",
        "specific",
        "0.35",
        ("--restricted", "--licence-authority", "FOOD-AUTH"),
    ),
)
SHIPMENTS = (
    ("SHP-2601", "NILDELTA", "sea", "ALEX", "2026-03-02T06:30:00Z"),
    ("SHP-2602", "NILDELTA", "sea", "ALEX", "2026-03-02T07:15:00Z"),
    ("SHP-2603", "ALEXAGRI", "sea", "ALEX", "2026-03-02T09:45:00Z"),
)


def seed_the_book(desk: Desk) -> dict[str, Any]:
    """Put the morning's standing data on the book: traders, headings, a rate, a bond, a licence."""
    keys: dict[str, Any] = {"traders": {}, "headings": {}, "shipments": {}}
    desk.ok("fx", "record", "--currency", "EUR", "--rate", "1.10", "--effective-from", "2026-01-01T00:00:00Z")
    for code, name, tax_id in TRADERS:
        desk.ok("trader", "add", "--code", code, "--name", name, "--tax-id", tax_id)
        keys["traders"][code] = code
    for code, description, unit, basis, rate, extra in HEADINGS:
        args = ["tariff", "add", "--code", code, "--description", description, "--unit", unit]
        args += ["--basis", basis]
        args += ["--ad-valorem", rate] if basis == "ad_valorem" else ["--specific", rate]
        desk.ok(*args, *extra)
        keys["headings"][code] = code
    for reference, trader, mode, port, arrival in SHIPMENTS:
        desk.ok(
            "shipment",
            "add",
            "--reference",
            reference,
            "--trader",
            trader,
            "--mode",
            mode,
            "--port",
            port,
            "--arrival",
            arrival,
        )
        keys["shipments"][reference] = reference
    return keys


def open_the_facilities(desk: Desk) -> dict[str, Any]:
    """The credit and permissions the day leans on: a bond, a licence and a quota."""
    bond = desk.ok(
        "bond",
        "add",
        "--trader",
        "NILDELTA",
        "--reference",
        "BND-2601",
        "--kind",
        "surety",
        "--limit",
        "25000",
        "--valid-until",
        "2027-03-01T00:00:00Z",
    )
    licence = desk.ok(
        "licence",
        "add",
        "--trader",
        "NILDELTA",
        "--heading",
        "2202.10",
        "--authority",
        "FOOD-AUTH",
        "--reference",
        "LIC-2601",
        "--from",
        "2026-01-01",
        "--to",
        "2026-12-31",
    )
    quota = desk.ok(
        "quota",
        "open",
        "--heading",
        "2202.10",
        "--limit",
        "50000",
        "--rate",
        "0%",
        "--from",
        "2026-01-01",
        "--to",
        "2026-06-30",
    )
    return {"bond": bond, "licence": licence, "quota": quota}


def the_laptop_declaration(desk: Desk) -> str:
    """Ten pallets of laptops at 42,500 EUR, the biggest lodgement of the morning."""
    number = "DECL-2603-001"
    desk.ok(
        "declaration",
        "create",
        "--number",
        number,
        "--shipment",
        "SHP-2601",
        "--currency",
        "EUR",
        "--freight",
        "1850",
        "--insurance",
        "425",
    )
    desk.ok(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptops, 14 inch, palletised",
        "--quantity",
        "420",
        "--unit-price",
        "101.19",
        "--origin",
        "DE",
    )
    return number


def the_water_declaration(desk: Desk) -> str:
    """18,000 litres of sweetened water, the licence-and-quota case of the day."""
    number = "DECL-2603-002"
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
        "640",
        "--insurance",
        "180",
    )
    desk.ok(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "2202.10",
        "--description",
        "Sweetened water, 330ml cans",
        "--quantity",
        "18000",
        "--unit-price",
        "0.42",
        "--origin",
        "IT",
        "--licence",
        "LIC-2601",
    )
    return number
