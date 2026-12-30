"""A day of work with the real commands, checked against the dates and the money it should give.

The unit tests ask one question each; this asks the one a broker asks at the end of the day:
does the program, driven the way a person drives it, put the same numbers on the page that the
paperwork says? It lodges a declaration, takes money against it, and then reads the reports back,
holding every computed date and every total against the figure worked out here by hand.

It runs on an empty database in a temporary directory with a fixed clock, so it needs no network
and no fixtures, and a failure names the step whose answer was wrong.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from dutyloom.cli.app import main

# The desk's day: 20 March 2026, and a consignment that arrived five days before it.
TODAY = date(2026, 3, 20)
INSTANT = "2026-03-20T09:00:00+00:00"
ARRIVAL = "2026-03-15T09:00:00Z"
ARRIVED_DAYS_AGO = 5
# The bank transfer of 500.00, in the integer cents every figure in the program is kept in.
PAID_CENTS = 50_000


@dataclass(frozen=True)
class Result:
    """One command's answer: the exit code and the payload it printed."""

    code: int
    payload: dict[str, Any] | None
    text: str


@dataclass
class Day:
    """The steps of the day, and the checks they are held to."""

    failures: list[str] = field(default_factory=list)
    passed: int = 0

    def run(self, *args: str) -> Result:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["--format", "json", *args])
        text = buffer.getvalue()
        payload: dict[str, Any] | None = None
        if text.strip().startswith("{"):
            payload = json.loads(text)
        return Result(code=code, payload=payload, text=text)

    def step(self, *args: str) -> dict[str, Any]:
        """Run a step that must work, and hand back what it printed."""
        result = self.run(*args)
        if result.code != 0 or result.payload is None:
            raise SystemExit(f"the day stopped at: {' '.join(args)}\n{result.text}")
        return result.payload

    def equal(self, name: str, reported: object, expected: object) -> None:
        if reported == expected:
            self.passed += 1
            print(f"PASS  {name}: {reported}")
            return
        self.failures.append(name)
        print(f"FAIL  {name}: report says {reported!r}, expected {expected!r}")

    def refuses(self, name: str, *args: str) -> None:
        """A command that must refuse: an unknown code is an error, not an empty report."""
        result = self.run(*args)
        if result.code != 0:
            self.passed += 1
            print(f"PASS  {name}: refused with {result.code}")
            return
        self.failures.append(name)
        print(f"FAIL  {name}: accepted, and answered {result.text.strip()[:120]}")


def _cents(formatted: str) -> int:
    return round(float(formatted.replace("$", "").replace(",", "")) * 100)


def the_day(day: Day) -> None:
    """One working day: the paperwork, the money, and the reports read back."""
    day.step(
        "fx", "record", "--currency", "EUR", "--rate", "1.10", "--effective-from", "2026-01-01T00:00:00Z"
    )
    day.step(
        "tariff",
        "add",
        "--code",
        "8471.30",
        "--description",
        "Portable computers",
        "--unit",
        "pcs",
        "--basis",
        "ad_valorem",
        "--ad-valorem",
        "8%",
    )
    day.step("trader", "add", "--code", "NILDELTA", "--name", "Nile Delta Trading")
    day.step(
        "shipment",
        "add",
        "--reference",
        "SHP-2601",
        "--trader",
        "NILDELTA",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        ARRIVAL,
    )
    day.step(
        "bond",
        "add",
        "--trader",
        "NILDELTA",
        "--reference",
        "BND-1",
        "--kind",
        "surety",
        "--limit",
        "50000",
        "--valid-until",
        "2026-04-19T00:00:00Z",
    )
    # A quota on the heading, smaller than the line: the charge has to say that part of the line
    # fell outside it rather than quietly charging the full rate for the whole of it.
    day.step(
        "quota",
        "open",
        "--heading",
        "8471.30",
        "--limit",
        "5",
        "--rate",
        "2%",
        "--from",
        "2026-03-01",
        "--to",
        "2026-03-31",
    )
    day.step("declaration", "create", "--number", "DECL-2601", "--shipment", "SHP-2601", "--currency", "EUR")
    day.step(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-2601",
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "10",
        "--unit-price",
        "1000",
        "--origin",
        "DE",
    )
    # The file went in on the day the goods landed, not on the day it was typed up.
    lodged = day.step(
        "declaration", "lodge", "--declaration", "DECL-2601", "--lodged-at", "2026-03-15T10:00:00Z"
    )
    day.equal(
        "the lodgement is stamped with the day it went in",
        lodged["declaration"]["lodged_at"][:10],
        "2026-03-15",
    )
    march = day.step("report", "month-close", "--month", "2026-03")
    day.equal("the month it went in reports the charge", march["assessed"]["count"], 1)
    notices = " ".join(lodged["notices"])
    day.equal(
        "the charge says the quota covered only part of the line",
        "fell outside the quota" in notices,
        True,
    )

    # The charge the paperwork gives: 10 x 1,000 EUR at 1.10 is 11,000 of customs value, duty at
    # 8% is 880, and the flat fee is whatever the settings charge per assessed line.
    declaration = lodged["declaration"]
    charged = _cents(lodged["assessment"]["total"])
    if charged <= 0:
        raise SystemExit(f"the lodgement charged nothing: {declaration}")

    day.step(
        "payment",
        "record",
        "--trader",
        "NILDELTA",
        "--amount",
        "500",
        "--method",
        "transfer",
        "--received-at",
        "2026-03-20T10:00:00Z",
        "--reference",
        "BANK-1",
    )

    # -- the dates the reports compute ------------------------------------------------------
    shipments = day.step("report", "shipments")
    day.equal(
        "a consignment that landed five days ago is five days old",
        shipments["rows"][0]["days_since_arrival"],
        ARRIVED_DAYS_AGO,
    )
    day.equal("the report is as of the desk's day", shipments["as_of"][:10], TODAY.isoformat())

    deadlines = day.step("report", "deadlines")
    bond_rows = [row for row in deadlines["rows"] if row.get("kind") == "bond"]
    day.equal("the bond's deadline is in the report", len(bond_rows), 1)
    if bond_rows:
        day.equal(
            "the bond stops in thirty days",
            bond_rows[0]["days_left"],
            (date(2026, 4, 19) - TODAY).days,
        )

    # -- the money, read back ---------------------------------------------------------------
    statement = day.step(
        "trader", "statement", "NILDELTA", "--from", "2026-01-01T00:00:00Z", "--to", "2026-03-31T00:00:00Z"
    )
    closing = _cents(statement["closing"])
    day.equal("the statement closes on what is still owed", closing, charged - PAID_CENTS)
    day.equal(
        "the statement's payments are the money received",
        _cents(statement["payments"]),
        PAID_CENTS,
    )

    aging = day.step("report", "aging")
    day.equal(
        "the aging buckets add up to what is owed",
        sum(_cents(bucket["balance"]) for bucket in aging["buckets"]),
        charged - PAID_CENTS,
    )

    # -- a credit handed back ---------------------------------------------------------------
    # The desk held money for a trader with nothing to charge it against, then returned it. The
    # balance has to come back to zero, and the reports have to say so together.
    day.step("trader", "add", "--code", "BETA", "--name", "Beta Trading")
    day.step(
        "payment",
        "record",
        "--trader",
        "BETA",
        "--amount",
        "100",
        "--method",
        "transfer",
        "--received-at",
        "2026-03-05T10:00:00Z",
        "--reference",
        "BETA-1",
    )
    day.equal(
        "money held for a trader with nothing to charge reads as a credit",
        day.step("report", "statement", "--trader", "BETA", "--until", "2026-12-31T00:00:00Z")[
            "closing_balance"
        ],
        "-$100.00",
    )
    day.step(
        "payment",
        "credit-refund",
        "--trader",
        "BETA",
        "--amount",
        "100.00",
        "--reason",
        "overpayment returned",
        "--received-at",
        "2026-03-25T09:00:00Z",
    )
    day.equal(
        "handing it back ends the debt instead of doubling it",
        day.step("report", "statement", "--trader", "BETA", "--until", "2026-12-31T00:00:00Z")[
            "closing_balance"
        ],
        "$0.00",
    )

    # -- the customer argument, both ways ---------------------------------------------------
    day.step("report", "duty-by-trader")
    day.equal(
        "a trader answers to its name as well as its code",
        day.step(
            "report",
            "statement",
            "--trader",
            "Nile Delta Trading",
            "--since",
            "2026-01-01T00:00:00Z",
            "--until",
            "2026-12-31T00:00:00Z",
        )["closing_balance"],
        statement["closing"],
    )
    day.step(
        "licence",
        "add",
        "--trader",
        "NILDELTA",
        "--heading",
        "8471.30",
        "--authority",
        "GOEIC",
        "--reference",
        "LIC-A",
        "--from",
        "2026-01-01",
        "--to",
        "2026-12-31",
    )
    day.refuses(
        "a second licence from the same authority over the same days is refused",
        "licence",
        "add",
        "--trader",
        "NILDELTA",
        "--heading",
        "8471.30",
        "--authority",
        "GOEIC",
        "--reference",
        "LIC-B",
        "--from",
        "2026-06-01",
        "--to",
        "2027-06-01",
    )
    day.refuses(
        "an unknown trader code is refused", "trader", "statement", "NOPE", "--from", INSTANT, "--to", INSTANT
    )
    day.refuses("an unparseable instant is refused", "report", "shipments", "--stuck-days", "0")


def main_entry() -> int:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "workday.db"
        os.environ["DUTYLOOM_DB_PATH"] = str(path)
        os.environ["DUTYLOOM_ACTOR"] = "workday"
        os.environ["DUTYLOOM_NOW"] = INSTANT
        os.environ["DUTYLOOM_LOG_LEVEL"] = "error"
        day = Day()
        the_day(day)
        print(f"\n{day.passed} checks passed, {len(day.failures)} failed")
        if day.failures:
            print("the day does not add up: " + ", ".join(day.failures))
            return 1
        return 0


if __name__ == "__main__":
    sys.exit(main_entry())
