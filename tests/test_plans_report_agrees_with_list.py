"""The plans report counts the plans the plan list names.

A payment plan is a promise about future money; a report that counts one plan while the list shows two
leaves a trader's schedule unread.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def test_the_report_counts_the_plans(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.plan(lodged["assessment_id"])
    report = cli("report", "plans")
    listed = cli("payment", "plan-list")
    assert report.code == 0
    assert listed.code == 0
    assert report.payload is not None
    assert listed.payload is not None
    assert report.payload["plans"] == len(listed.payload["rows"]) == 1
