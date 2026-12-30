"""Seed more rows than any page size, run every money report, and compare it with SQL.

A report is only worth what its figure is worth. The cheap way to find out whether a report is
reading the whole book is to put more rows on the book than any default page size and then ask
the database the same question the report answers: if the two numbers disagree, the report is
reading a page and calling it a total.

The run needs no network and no fixtures beyond the package itself: it builds a database in a
temporary directory, drives the real CLI, and reads the same file with SQLite to check the
answers. It exits non-zero on the first disagreement, and prints every check either way.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dutyloom.cli.app import main

# More rows than the largest page size the reports used to carry, so a report that reads a page
# cannot accidentally agree with the book.
TRADERS = 60
PAYING = 20
INSTANT = "2026-03-20T09:00:00+00:00"


@dataclass(frozen=True)
class Result:
    """One command's answer: the exit code and the payload it printed."""

    code: int
    payload: dict[str, Any] | None
    text: str


def _run(*args: str) -> Result:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = main(["--format", "json", *args])
    text = buffer.getvalue()
    payload: dict[str, Any] | None = None
    if text.strip().startswith("{"):
        payload = json.loads(text)
    return Result(code=code, payload=payload, text=text)


def _ok(run: Callable[..., Result], *args: str) -> dict[str, Any]:
    result = run(*args)
    if result.code != 0 or result.payload is None:
        raise SystemExit(f"seeding failed: {' '.join(args)}\n{result.text}")
    return result.payload


def _cents(formatted: str) -> int:
    """A money string from a payload, back to integer cents."""
    return round(float(formatted.replace("$", "").replace(",", "")) * 100)


def _seed(run: Callable[..., Result]) -> None:
    _ok(
        run, "fx", "record", "--currency", "EUR", "--rate", "1.10", "--effective-from", "2026-01-01T00:00:00Z"
    )
    _ok(
        run,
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
    for index in range(TRADERS):
        code = f"TRD-{index:03d}"
        _ok(run, "trader", "add", "--code", code, "--name", f"Trader {index:03d} Ltd")
        _ok(
            run,
            "shipment",
            "add",
            "--reference",
            f"SHP-{index:03d}",
            "--trader",
            code,
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-03-01T09:00:00Z",
        )
        _ok(
            run,
            "declaration",
            "create",
            "--number",
            f"DECL-{index:03d}",
            "--shipment",
            f"SHP-{index:03d}",
            "--currency",
            "EUR",
        )
        _ok(
            run,
            "declaration",
            "add-line",
            "--declaration",
            f"DECL-{index:03d}",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "2",
            "--unit-price",
            str(100 + index),
            "--origin",
            "DE",
        )
        _ok(run, "declaration", "lodge", "--declaration", f"DECL-{index:03d}")
        if index < PAYING:
            _ok(
                run,
                "payment",
                "record",
                "--trader",
                code,
                "--amount",
                "50",
                "--method",
                "transfer",
                "--received-at",
                "2026-03-15T10:00:00Z",
                "--reference",
                f"REF-{index:03d}",
            )


def _sql(path: Path, query: str) -> int:
    with contextlib.closing(sqlite3.connect(path)) as connection:
        row = connection.execute(query).fetchone()
    return int(row[0]) if row else 0


def _charged(path: Path) -> int:
    return _sql(
        path,
        "SELECT COALESCE(SUM(a.total_cents), 0) FROM assessments a "
        "JOIN declarations d ON d.id = a.declaration_id "
        "WHERE a.state = 'final' AND a.superseded_by IS NULL AND d.state <> 'void'",
    )


def _paid(path: Path) -> int:
    return _sql(
        path,
        "SELECT COALESCE(SUM(pa.amount_cents), 0) FROM payment_allocations pa "
        "JOIN payments p ON p.id = pa.payment_id WHERE p.reversed_at IS NULL",
    )


def _traders_with_charges(path: Path) -> int:
    return _sql(
        path,
        "SELECT COUNT(DISTINCT d.trader_id) FROM assessments a "
        "JOIN declarations d ON d.id = a.declaration_id "
        "WHERE a.state = 'final' AND a.superseded_by IS NULL AND d.state <> 'void'",
    )


class Checks:
    """Collects the checks and fails the run if any of them disagrees with SQL."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.passed = 0

    def equal(self, name: str, reported: int, expected: int) -> None:
        if reported == expected:
            self.passed += 1
            print(f"PASS  {name}: {reported}")
            return
        self.failures.append(name)
        print(f"FAIL  {name}: report says {reported}, SQL says {expected}")


def run(path: Path, run_command: Callable[..., Result], checks: Checks) -> None:
    """Ask every money report for its figure and hold it against the book."""
    charged = _charged(path)
    paid = _paid(path)
    outstanding = charged - paid

    payload = _ok(run_command, "report", "duty-by-trader")
    rows = payload["rows"]
    checks.equal("duty-by-trader rows", len(rows), _traders_with_charges(path))
    checks.equal(
        "duty-by-trader outstanding",
        sum(_cents(row["outstanding"]) for row in rows),
        outstanding,
    )

    payload = _ok(run_command, "report", "duty-by-month")
    months = payload.get("rows", payload.get("months", []))
    checks.equal(
        "duty-by-month charged",
        sum(_cents(row.get("assessed", row.get("charged", "$0.00"))) for row in months),
        charged,
    )

    payload = _ok(run_command, "report", "exposure")
    exposure_rows = payload.get("rows", [])
    checks.equal(
        "exposure outstanding",
        sum(_cents(row["outstanding"]) for row in exposure_rows),
        outstanding,
    )

    payload = _ok(run_command, "report", "aging")
    checks.equal(
        "aging total",
        sum(_cents(bucket["balance"]) for bucket in payload["buckets"]),
        outstanding,
    )

    payload = _ok(run_command, "report", "duty-by-heading")
    headings = payload.get("rows", [])
    checks.equal(
        "duty-by-heading duty",
        sum(_cents(row["duty"]) for row in headings),
        _sql(
            path,
            "SELECT COALESCE(SUM(a.duty_cents), 0) FROM assessments a "
            "JOIN declarations d ON d.id = a.declaration_id "
            "WHERE a.state = 'final' AND a.superseded_by IS NULL AND d.state <> 'void'",
        ),
    )


def main_entry() -> int:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "scale.db"
        os.environ["DUTYLOOM_DB_PATH"] = str(path)
        os.environ["DUTYLOOM_ACTOR"] = "scale-check"
        os.environ["DUTYLOOM_NOW"] = INSTANT
        os.environ["DUTYLOOM_LOG_LEVEL"] = "error"

        _seed(_run)
        checks = Checks()
        run(path, _run, checks)
        print(f"\n{checks.passed} checks passed, {len(checks.failures)} failed")
        if checks.failures:
            print("a report is reading a page and calling it a total: " + ", ".join(checks.failures))
            return 1
        return 0


if __name__ == "__main__":
    sys.exit(main_entry())
