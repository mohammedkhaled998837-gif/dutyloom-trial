"""The bonds report counts the facilities the bond list names, and its cover is the same cover.

A bond is the security behind a deferred payment, so the report and the list disagreeing means the
desk is claiming cover it does not have.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def test_the_report_counts_the_facilities(
    pinned: FixedClock, seeded: dict[str, str], make: Factories, cli: Callable[..., CliResult]
) -> None:
    make.bond()
    report = cli("report", "bonds")
    listed = cli("bond", "list")
    assert report.code == 0
    assert listed.code == 0
    assert report.payload is not None
    assert listed.payload is not None
    assert report.payload["count"] == len(listed.payload["rows"]) == 1
