"""``report top-traders``: the same book ranked three ways.

A broker on the phone asks who the biggest clients are, or who has stopped paying, and the
per-trader reports each sort by one fixed thing. The tests pin the three orders, that a trader
with nothing lodged in the window is left out, and that the position is assigned after the sort
rather than carried in from anywhere else.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.money import Money
from dutyloom.reports import leaderboard
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _row(trader: str, duty: int, outstanding: int = 0, declarations: int = 1) -> leaderboard.RankedTrader:
    return leaderboard.RankedTrader(
        position=0,
        trader=trader,
        name=f"{trader} Ltd",
        declarations=declarations,
        duty=Money(duty),
        outstanding=Money(outstanding),
    )


class TestSortKey:
    def test_by_duty_puts_the_largest_first(self) -> None:
        rows = [_row("A", 100), _row("B", 900)]
        rows.sort(key=leaderboard.sort_key(leaderboard.BY_DUTY))
        assert [row.trader for row in rows] == ["B", "A"]

    def test_by_outstanding_ignores_the_duty(self) -> None:
        rows = [_row("A", 900, 10), _row("B", 100, 500)]
        rows.sort(key=leaderboard.sort_key(leaderboard.BY_OUTSTANDING))
        assert [row.trader for row in rows] == ["B", "A"]

    def test_by_declarations_counts_the_files(self) -> None:
        rows = [_row("A", 900, declarations=1), _row("B", 100, declarations=9)]
        rows.sort(key=leaderboard.sort_key(leaderboard.BY_DECLARATIONS))
        assert [row.trader for row in rows] == ["B", "A"]

    def test_a_tie_breaks_on_the_code(self) -> None:
        rows = [_row("B", 100), _row("A", 100)]
        rows.sort(key=leaderboard.sort_key(leaderboard.BY_DUTY))
        assert [row.trader for row in rows] == ["A", "B"]


class TestCommand:
    def test_the_default_ranking_is_duty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "top-traders"))
        assert payload["ranking"] == leaderboard.BY_DUTY
        assert payload["rows"][0]["trader"] == "ACME"
        assert payload["rows"][0]["position"] == 1

    def test_the_duty_matches_the_row(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "top-traders"))
        assert payload["duty"] == payload["rows"][0]["duty"]

    def test_ranking_by_outstanding_works(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "top-traders", "--by", "outstanding"))
        assert payload["ranking"] == "outstanding"
        assert payload["outstanding"] == payload["rows"][0]["outstanding"]

    def test_a_trader_with_nothing_lodged_is_left_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("trader", "add", "--code", "BETA", "--name", "Beta Trading")
        payload = _json(cli("report", "top-traders"))
        assert payload["rows"] == []

    def test_a_window_before_the_work_reads_empty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "top-traders", "--until", "2000-01-01T00:00:00Z"))
        assert payload["rows"] == []
        assert payload["duty"] == "$0.00"

    def test_the_limit_keeps_the_top_only(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("trader", "add", "--code", "BETA", "--name", "Beta Trading")
        payload = _json(cli("report", "top-traders", "--limit", "1"))
        assert len(payload["rows"]) == 1

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "top-traders", "--limit", "0").code == 2

    def test_an_unknown_ranking_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "top-traders", "--by", "nonsense").code == 2
