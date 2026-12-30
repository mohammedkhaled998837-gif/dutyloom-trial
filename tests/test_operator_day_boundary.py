"""A month is the desk's month, not UTC's.

A desk in Cairo is two hours ahead of UTC, so its first two hours of a month fall in the previous UTC
month. The window was cut in UTC, and a payment taken at 00:10 on the first of the month was counted
in the month before: the close said one thing and the ledger another.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.clock import UTC, FixedClock
from tests.conftest import CliResult

# 00:10 on 1 March in Cairo is 22:10 on 28 February in UTC.
CAIRO_OPENING_MINUTE = "2026-02-28T22:10:00Z"
# 23:50 on 28 February in Cairo is 21:50 on 28 February in UTC.
CAIRO_LAST_MINUTE = "2026-02-28T21:50:00Z"


@pytest.fixture
def cairo(monkeypatch: pytest.MonkeyPatch, clock: FixedClock) -> FixedClock:
    """The desk works in Cairo, and the process believes it is the first of March there."""
    monkeypatch.setenv("DUTYLOOM_TZ", "Africa/Cairo")
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-03-01T00:10:00+02:00")
    clock.set(clock.now())
    return clock


def test_a_payment_after_midnight_belongs_to_the_new_month(
    seeded: dict[str, str], cairo: FixedClock, cli: Callable[..., CliResult]
) -> None:
    made = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        "10.00",
        "--received-at",
        CAIRO_OPENING_MINUTE,
        "--method",
        "transfer",
        "--no-allocate",
    )
    assert made.code == 0, made.text
    march = cli("report", "cash", "--month", "2026-03")
    february = cli("report", "cash", "--month", "2026-02")
    assert march.payload is not None
    assert february.payload is not None
    assert march.payload["received"]["count"] == 1
    assert february.payload["received"]["count"] == 0


def test_a_payment_before_midnight_belongs_to_the_old_month(
    seeded: dict[str, str], cairo: FixedClock, cli: Callable[..., CliResult]
) -> None:
    made = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        "10.00",
        "--received-at",
        CAIRO_LAST_MINUTE,
        "--method",
        "transfer",
        "--no-allocate",
    )
    assert made.code == 0, made.text
    march = cli("report", "cash", "--month", "2026-03")
    february = cli("report", "cash", "--month", "2026-02")
    assert march.payload is not None
    assert february.payload is not None
    assert february.payload["received"]["count"] == 1
    assert march.payload["received"]["count"] == 0


def test_the_window_says_which_calendar_it_used(
    seeded: dict[str, str], cairo: FixedClock, cli: Callable[..., CliResult]
) -> None:
    report = cli("report", "cash", "--month", "2026-03")
    assert report.payload is not None
    assert report.payload["starts_at"] == "2026-02-28T22:00:00Z"
    assert report.payload["calendar"] == "Africa/Cairo"


def test_a_utc_desk_keeps_the_utc_window(
    seeded: dict[str, str], pinned: FixedClock, cli: Callable[..., CliResult]
) -> None:
    report = cli("report", "cash", "--month", "2026-03")
    assert report.payload is not None
    assert report.payload["starts_at"] == "2026-03-01T00:00:00Z"
    assert UTC is not None
