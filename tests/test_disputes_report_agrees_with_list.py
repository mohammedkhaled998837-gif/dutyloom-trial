"""The disputes report counts the arguments the dispute list names, one for one.

A dispute freezes the debt behind it, so a report that counts two while the list shows one would have
the desk arguing about the wrong charge.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def test_the_report_counts_what_the_list_shows(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.dispute(lodged["declaration"])
    report = cli("report", "disputes")
    listed = cli("dispute", "list")
    assert report.code == 0
    assert listed.code == 0
    assert report.payload is not None
    assert listed.payload is not None
    assert report.payload["open"] == len(listed.payload["rows"]) == 1
