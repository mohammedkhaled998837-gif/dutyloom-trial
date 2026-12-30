"""The licences report and the expiring list answer the same question about the same window.

A licence that is about to lapse is the one thing a desk has to act on before it does; the report and
the list have to name the same licences.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult


def test_the_report_and_the_expiring_list_agree(
    pinned: FixedClock, seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    report = cli("report", "licences", "--expiring-days", "400")
    expiring = cli("licence", "expiring", "--within-days", "400")
    assert report.code == 0
    assert expiring.code == 0
    assert report.payload is not None
    assert expiring.payload is not None
    assert report.payload["expiring"] == len(expiring.payload["rows"])
