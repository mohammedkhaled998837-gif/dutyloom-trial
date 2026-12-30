"""The day book says how much quota the day spent, and the quota agrees about the same room.

A quota is the permission to import cheaply, so the day's burn is a figure the desk watches: it is what
tells them the free window is closing before the next shipment is priced at the full rate. The day book
reads it from the lines that carry the quota id, and the quota's own usage list is the same lines.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult


def _quota(cli: Callable[..., CliResult]) -> str:
    opened = cli(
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
    assert opened.code == 0, opened.text
    assert opened.payload is not None
    return str(opened.payload["quota"])


def _declare(cli: Callable[..., CliResult], number: str, quantity: str) -> None:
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
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "2202.10",
        "--description",
        "Sweetened water",
        "--quantity",
        quantity,
        "--unit-price",
        "0.42",
        "--origin",
        "IT",
        "--licence",
        "LIC-9",
    )
    assert added.code == 0, added.text
    lodged = cli("declaration", "lodge", "--declaration", number)
    assert lodged.code == 0, lodged.text
    assessed = cli("declaration", "assess", "--declaration", number)
    assert assessed.code == 0, assessed.text


def test_the_day_book_names_the_quota_the_day_spent(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    quota = _quota(cli)
    _declare(cli, "DECL-Q1", "18000")
    book = cli("report", "day", "--day", "2026-03-02")
    assert book.code == 0, book.text
    assert book.payload is not None
    rows = book.payload["quota"]
    assert len(rows) == 1
    assert rows[0]["quota"] == quota
    assert rows[0]["heading"] == "2202.10"
    assert rows[0]["declarations"] == 1


def test_the_day_book_and_the_quota_usage_are_the_same_lines(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    quota = _quota(cli)
    _declare(cli, "DECL-Q2", "9000")
    book = cli("report", "day", "--day", "2026-03-02")
    usage = cli("quota", "usage", "--quota", quota)
    assert book.payload is not None
    assert usage.payload is not None
    assert book.payload["quota"][0]["lines"] == len(usage.payload["lines"])


def test_a_day_with_no_lodgement_spends_no_quota(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    _quota(cli)
    book = cli("report", "day", "--day", "2026-01-05")
    assert book.payload is not None
    assert book.payload["quota"] == []


def test_the_week_totals_the_quota_the_days_spent(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    _quota(cli)
    _declare(cli, "DECL-Q3", "4000")
    week = cli("report", "week", "--days", "3", "--ending", "2026-03-02")
    assert week.payload is not None
    assert week.payload["rows"][-1]["quota"][0]["declarations"] == 1
