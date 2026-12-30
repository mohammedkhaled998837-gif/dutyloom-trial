"""The refunds report and the claims behind it are one list read twice.

`report refunds` counts what is open and for how long; the claims themselves are the rows. A claim
opened today has to appear in both, or the desk chases a refund the report does not know about.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _claim(make: Factories, cli: Callable[..., CliResult]) -> str:
    number = make.paid("DECL-5")
    shown = cli("declaration", "show", "--declaration", number)
    assert shown.payload is not None
    assessment = str(shown.payload["rows"][0]["assessments"][0]["id"])
    make.payment(amount="12.00", allocate=True)
    return make.refund_claim(assessment, amount="2.00")


def test_an_open_claim_shows_in_the_report(
    pinned: FixedClock, seeded: dict[str, str], make: Factories, cli: Callable[..., CliResult]
) -> None:
    _claim(make, cli)
    report = cli("report", "refunds")
    assert report.code == 0, report.text
    assert report.payload is not None
    assert report.payload["oldest_open_days"] == 0
    rows = cli("payment", "refund-list")
    assert rows.code == 0, rows.text
    assert rows.payload is not None
    assert len(rows.payload["rows"]) == 1
