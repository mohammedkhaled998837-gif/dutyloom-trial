"""The documents report and a declaration's own document list count the same filings.

The report answers "what did we file this month" and the declaration answers "what is on this one".
Asked about the same declaration, they must count the same rows.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def test_the_report_and_the_declaration_agree(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    filed = cli("declaration", "documents", "DECL-1")
    assert filed.code == 0, filed.text
    assert filed.payload is not None
    on_the_declaration = filed.payload["documents"]
    report = cli("report", "documents", "--since", "2026-03-01T00:00:00Z", "--until", "2026-03-31T23:59:59Z")
    assert report.code == 0, report.text
    assert report.payload is not None
    assert report.payload["documents"] == on_the_declaration
