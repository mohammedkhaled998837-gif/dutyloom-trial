"""Duty per heading per month, with each heading's own direction."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.reports import duty_matrix
from dutyloom.reports.month_close import MonthWindow
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _month() -> str:
    return datetime.now(tz=UTC).strftime("%Y-%m")


class TestDutyMatrixCommand:
    def test_an_empty_book_has_no_rows(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "duty-matrix"))
        assert payload["rows"] == []
        assert payload["grand_total"] == "$0.00"
        assert len(payload["months"]) == 6

    def test_a_lodged_declaration_lands_in_the_last_column(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-matrix"))
        assert payload["months"][-1] == _month()
        assert payload["totals"][-1] != "$0.00"
        rows = payload["rows"]
        assert len(rows) == 2
        headings = {row["heading"] for row in rows}
        assert headings == {"8471.30", "2202.10"}

    def test_the_biggest_heading_comes_first(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-matrix"))
        first = payload["rows"][0]
        assert first["heading"] == "8471.30"
        assert first["description"] == "Portable computers"

    def test_one_month_is_flat_by_definition(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-matrix", "--months", "1"))
        assert len(payload["months"]) == 1
        assert all(row["trend"] == "flat" for row in payload["rows"])

    def test_the_heading_limit_keeps_the_biggest(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-matrix", "--headings", "1"))
        assert len(payload["rows"]) == 1

    def test_a_bad_month_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "duty-matrix", "--month", "2026-13").code == 2

    def test_zero_months_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "duty-matrix", "--months", "0").code == 2

    def test_zero_headings_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "duty-matrix", "--headings", "0").code == 2


class TestMatrixArithmetic:
    def test_the_windows_run_oldest_first_and_end_on_the_month(self) -> None:
        windows = duty_matrix.windows_ending(MonthWindow.parse("2026-03"), 3)
        assert [window.label for window in windows] == ["2026-01", "2026-02", "2026-03"]

    def test_a_window_list_crosses_the_year_boundary(self) -> None:
        windows = duty_matrix.windows_ending(MonthWindow.parse("2026-02"), 3)
        assert [window.label for window in windows] == ["2025-12", "2026-01", "2026-02"]

    def test_one_month_is_one_window(self) -> None:
        assert len(duty_matrix.windows_ending(MonthWindow.parse("2026-07"), 1)) == 1

    def test_a_row_trends_up_when_the_last_month_is_bigger(self) -> None:
        row = duty_matrix.MatrixRow(
            heading="8471.30",
            description="Laptops",
            months=(Money(100), Money(300)),
        )
        assert row.trend == "up"
        assert row.total.cents == 400

    def test_a_row_trends_down_when_the_last_month_is_smaller(self) -> None:
        row = duty_matrix.MatrixRow(heading="x", description="", months=(Money(300), Money(100)))
        assert row.trend == "down"

    def test_a_row_is_flat_when_the_two_months_match(self) -> None:
        row = duty_matrix.MatrixRow(heading="x", description="", months=(Money(100), Money(100)))
        assert row.trend == "flat"

    def test_the_column_totals_add_the_rows(self) -> None:
        rows = (
            duty_matrix.MatrixRow(heading="a", description="", months=(Money(10), Money(20))),
            duty_matrix.MatrixRow(heading="b", description="", months=(Money(5), Money(7))),
        )
        matrix = duty_matrix.DutyMatrix(labels=("2026-01", "2026-02"), rows=rows, as_of=datetime.now(tz=UTC))
        totals = matrix.column_totals()
        assert [total.cents for total in totals] == [15, 27]
        assert matrix.total.cents == 42
