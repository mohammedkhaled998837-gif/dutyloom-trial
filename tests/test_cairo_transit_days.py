"""The deadline's date decides days left and its instant decides overdue status."""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from contextlib import redirect_stdout
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from dutyloom.cli.app import main
from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories

CAIRO = ZoneInfo("Africa/Cairo")


def _output(report: str, fmt: str) -> str:
    stream = io.StringIO()
    with redirect_stdout(stream):
        assert main(["--format", fmt, "report", report]) == 0
    return stream.getvalue()


@pytest.mark.parametrize(
    ("day", "hour", "days_left", "overdue"),
    [
        (2, 22, 1, 0),  # March 3 minus March 2 is one, even with just ten hours left.
        (3, 0, 0, 0),  # Both are March 3 in Cairo. UTC still says March 2 at midnight.
        (3, 7, 0, 0),  # Due in an hour, on the same date.
        (3, 8, 0, 0),  # Equality is still on time.
        (3, 9, 0, 1),  # Same date, but an hour past the deadline.
        (4, 9, -1, 1),  # March 3 minus March 4 is -1, even after 25 hours.
    ],
)
def test_transit_and_deadlines_agree(
    monkeypatch: pytest.MonkeyPatch,
    clock: FixedClock,
    cli: Callable[..., CliResult],
    make: Factories,
    day: int,
    hour: int,
    days_left: int,
    overdue: int,
) -> None:
    monkeypatch.setenv("DUTYLOOM_TZ", CAIRO.key)
    clock.set(datetime(2026, 3, 2, 8, tzinfo=CAIRO))
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())
    number = make.lodged()
    bond = make.bond()
    opened = cli(
        "bond",
        "transit-open",
        "--declaration",
        number,
        "--bond",
        bond,
        "--destination",
        "EGALY",
        "--days",
        "1",
    )
    assert opened.code == 0, opened.text
    clock.set(datetime(2026, 3, day, hour, tzinfo=CAIRO))
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())
    for name, on_time in [("transit", "closing"), ("deadlines", "due")]:
        result = cli("report", name)
        assert result.code == 0, result.text
        assert len(result.rows()) == 1
        status = "overdue" if overdue else on_time
        assert result.first()["days_left"] == days_left
        assert result.first()["status"] == status
        assert result.payload["overdue"] == overdue
        if name == "transit":
            assert result.payload["closing"] == 1 - overdue
        csv_rows = list(csv.DictReader(io.StringIO(_output(name, "csv"))))
        assert [(r["days_left"], r["status"]) for r in csv_rows] == [(str(days_left), status)]
        table = _output(name, "table")
        assert f"overdue: {overdue}" in table
        cells = [line.replace("│", " ").replace("|", " ").split() for line in table.splitlines()]
        assert any(row[-2:] == [str(days_left), status] for row in cells), table

    today = cli("report", "deadlines", "--days", "0")
    assert today.code == 0, today.text
    assert len(today.rows()) == int(days_left <= 0)
    assert cli("bond", "show", bond).payload["overdue_transits"] == overdue
    assert cli("bond", "transit-overdue").payload["overdue"] == overdue
    alerts = cli("report", "exceptions")
    assert alerts.code == 0, alerts.text
    assert sum(row["kind"] == "transit_overdue" for row in alerts.rows()) == overdue
