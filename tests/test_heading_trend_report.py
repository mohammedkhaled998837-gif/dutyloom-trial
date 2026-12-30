"""``report heading-trend``: one heading, month by month.

A broker quoting a year of one product needs that heading's own history, not the book's. The
tests pin the window arithmetic, that a month with nothing assessed keeps its zero row instead
of vanishing, and that the rate is derived from the money rather than restated.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.money import Money
from dutyloom.reports import heading_trend
from dutyloom.reports.month_close import MonthWindow
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestShift:
    def test_a_month_back_stays_in_the_year(self) -> None:
        assert heading_trend.shift(MonthWindow(year=2026, month=3), 2).label == "2026-01"

    def test_crossing_a_year_backwards(self) -> None:
        assert heading_trend.shift(MonthWindow(year=2026, month=2), 3).label == "2025-11"

    def test_a_full_year_back(self) -> None:
        assert heading_trend.shift(MonthWindow(year=2026, month=6), 12).label == "2025-06"

    def test_no_shift_is_the_same_month(self) -> None:
        assert heading_trend.shift(MonthWindow(year=2026, month=12), 0).label == "2026-12"


class TestRate:
    def test_the_rate_is_derived_from_the_money(self) -> None:
        month = heading_trend.HeadingMonth(
            month="2026-03",
            declarations=1,
            lines=2,
            customs_value=Money(1_000_00),
            duty=Money(80_00),
            tax=Money(10_00),
        )
        assert month.effective_rate_bp == 800

    def test_no_value_has_no_rate(self) -> None:
        month = heading_trend.HeadingMonth(
            month="2026-03",
            declarations=0,
            lines=0,
            customs_value=Money.zero(),
            duty=Money.zero(),
            tax=Money.zero(),
        )
        assert month.effective_rate_bp == 0


class TestCommand:
    def test_a_heading_with_no_history_reads_zeroes(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "heading-trend", "--heading", "8471.30", "--months", "3"))
        assert payload["months"] == 3
        assert payload["duty"] == "$0.00"
        assert payload["busiest_month"] is None
        assert len(payload["rows"]) == 3

    def test_the_rows_run_oldest_first(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "heading-trend", "--heading", "8471.30", "--months", "3"))
        months = [row["month"] for row in payload["rows"]]
        assert months == sorted(months)

    def test_the_assessed_heading_shows_its_duty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "heading-trend", "--heading", "8471.30", "--months", "1"))
        row = payload["rows"][-1]
        assert row["declarations"] >= 1
        assert row["duty"].startswith("$")
        assert payload["busiest_month"] == row["month"]

    def test_an_unknown_heading_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "heading-trend", "--heading", "0000.00").code == 2

    def test_a_month_count_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "heading-trend", "--heading", "8471.30", "--months", "0").code == 2

    def test_the_window_ends_on_the_month_asked_for(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(
            cli("report", "heading-trend", "--heading", "8471.30", "--month", "2026-03", "--months", "2")
        )
        assert [row["month"] for row in payload["rows"]] == ["2026-02", "2026-03"]
