"""A window that ends before it starts is refused once, the same way everywhere.

Five queries read a date window: payments, assessments, write-offs, refunds and the document
register. Each checked the window itself, and two of them refused with no details at all, so a
reader was told the window was wrong without being told which window.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

import pytest

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.store.sql import require_window
from tests.conftest import CliResult


def _window(start: str, end: str) -> tuple[datetime, datetime]:
    return (
        datetime.fromisoformat(start).replace(tzinfo=timezone.utc),
        datetime.fromisoformat(end).replace(tzinfo=timezone.utc),
    )


class TestTheRule:
    def test_a_backwards_window_is_refused(self) -> None:
        start, end = _window("2026-03-31T00:00:00", "2026-03-01T00:00:00")
        with pytest.raises(DutyloomError) as caught:
            require_window(start, end)
        assert caught.value.code is ErrorCode.INVALID_PERIOD

    def test_the_refusal_names_both_ends(self) -> None:
        start, end = _window("2026-03-31T00:00:00", "2026-03-01T00:00:00")
        with pytest.raises(DutyloomError) as caught:
            require_window(start, end)
        assert caught.value.details["start"] == format_instant(start)
        assert caught.value.details["end"] == format_instant(end)

    def test_a_window_of_one_day_is_allowed(self) -> None:
        start, end = _window("2026-03-01T00:00:00", "2026-03-01T00:00:00")
        require_window(start, end)


class TestEveryReportRefusesTheSameWay:
    def test_the_document_register(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "documents", "--from", "2026-03-31T00:00:00Z", "--to", "2026-03-01T00:00:00Z")
        assert result.code == 2

    def test_the_receipts_report(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "receipts", "--from", "2026-03-31T00:00:00Z", "--to", "2026-03-01T00:00:00Z")
        assert result.code == 2

    def test_the_duty_report(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "duty", "--from", "2026-03-31T00:00:00Z", "--to", "2026-03-01T00:00:00Z")
        assert result.code == 2

    def test_the_write_off_report(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli(
            "report",
            "write-off",
            "--from",
            "2026-03-31T00:00:00Z",
            "--to",
            "2026-03-01T00:00:00Z",
        )
        assert result.code == 2

    def test_the_refunds_report(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "refunds", "--from", "2026-03-31T00:00:00Z", "--to", "2026-03-01T00:00:00Z")
        assert result.code == 2
