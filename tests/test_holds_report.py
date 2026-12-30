"""Declarations held for inspection, and how long they have waited."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import holds
from dutyloom.spec.enums import DeclarationState
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _hold(cli: Callable[..., CliResult], reason: str = "inspection") -> None:
    assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", reason).code == 0


class TestHoldsReport:
    def test_nothing_held_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "holds"))
        assert payload["rows"] == []
        assert payload["held"] == 0
        assert payload["oldest_days"] == 0
        assert payload["at_stake"] == "$0.00"

    def test_a_held_declaration_shows_with_its_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "customs inspection")
        payload = _json(cli("report", "holds"))
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["reason"] == "customs inspection"
        assert row["resume_state"] == "assessed"
        assert row["outstanding"] == lodged["total"]
        assert payload["at_stake"] == lodged["total"]

    def test_a_cleared_hold_leaves_the_report(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli)
        assert cli("declaration", "clear", "--declaration", "DECL-1").code == 0
        assert _json(cli("report", "holds"))["held"] == 0

    def test_the_held_days_are_counted(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _hold(cli)
        payload = _json(cli("report", "holds"))
        assert payload["rows"][0]["age_days"] >= 0
        assert payload["oldest_days"] == payload["rows"][0]["age_days"]


class TestHoldReviewWindow:
    def test_the_default_window_is_a_fortnight(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _json(cli("config", "show"))["hold_review_days"] == 14

    def test_the_window_can_be_set(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("config", "set-hold-review", "--days", "3").code == 0
        assert _json(cli("config", "show"))["hold_review_days"] == 3

    def test_a_window_below_one_day_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-hold-review", "--days", "0").code == 2

    def test_a_fresh_hold_is_inside_its_window(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli)
        payload = _json(cli("report", "holds"))
        row = payload["rows"][0]
        assert row["overdue"] is False
        assert row["overdue_days"] == 0
        assert row["review_by"] is not None
        assert payload["overdue"] == 0
        assert payload["overdue_at_stake"] == "$0.00"

    def test_a_hold_past_its_window_is_overdue(
        self, lodged: dict[str, str], repos: Repos, later: Callable[[int], None]
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.set_hold(
            declaration.id,
            held_at=format_instant(repos.session.clock.now()),
            reason="inspection",
            resume_state=declaration.state.value,
        )
        repos.declarations.update_state(declaration.id, DeclarationState.ON_HOLD)
        later(20)
        report = holds.build(repos)
        assert report.overdue == 1
        assert report.lines[0].overdue_days == 6
        assert report.lines[0].is_overdue is True
        assert report.overdue_at_stake.cents == report.at_stake.cents

    def test_a_longer_window_makes_the_same_hold_fresh(
        self, lodged: dict[str, str], repos: Repos, later: Callable[[int], None]
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.set_hold(
            declaration.id,
            held_at=format_instant(repos.session.clock.now()),
            reason="inspection",
            resume_state=declaration.state.value,
        )
        repos.declarations.update_state(declaration.id, DeclarationState.ON_HOLD)
        repos.settings.set_hold_review_days(60)
        later(20)
        report = holds.build(repos)
        assert report.overdue == 0
        assert report.lines[0].overdue_days == 0


def _line(reason: str, age: int, cents: int, overdue: int = 0) -> holds.HoldLine:
    return holds.HoldLine(
        declaration=f"DECL-{reason}-{age}",
        trader="ACME",
        reason=reason,
        resume_state="lodged",
        age_days=age,
        outstanding=Money(cents),
        review_by=None,
        overdue_days=overdue,
    )


class TestReasonsOf:
    def test_the_same_reason_written_twice_is_one_row(self) -> None:
        rows = holds.reasons_of([_line("Customs  Inspection", 3, 100), _line("customs inspection", 5, 200)])
        assert len(rows) == 1
        assert rows[0].count == 2
        assert rows[0].oldest_days == 5
        assert rows[0].outstanding.cents == 300

    def test_the_first_spelling_is_the_one_shown(self) -> None:
        rows = holds.reasons_of([_line("Customs Inspection", 1, 100), _line("customs inspection", 1, 100)])
        assert rows[0].reason == "Customs Inspection"

    def test_a_blank_reason_keeps_its_own_row(self) -> None:
        rows = holds.reasons_of([_line("", 1, 100)])
        assert rows[0].reason == "unstated"

    def test_the_most_frequent_reason_leads(self) -> None:
        rows = holds.reasons_of([_line("docs", 1, 100), _line("docs", 1, 100), _line("value", 1, 900)])
        assert [row.reason for row in rows] == ["docs", "value"]

    def test_overdue_holds_are_counted_per_reason(self) -> None:
        rows = holds.reasons_of([_line("docs", 1, 100, overdue=4), _line("docs", 1, 100)])
        assert rows[0].overdue == 1

    def test_nothing_held_folds_to_nothing(self) -> None:
        assert holds.reasons_of([]) == ()


class TestByReason:
    def test_the_payload_carries_the_reasons_by_default(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "customs inspection")
        payload = _json(cli("report", "holds"))
        assert payload["grouped_by"] == "declaration"
        reasons = payload["reasons"]
        assert isinstance(reasons, list)
        assert reasons[0]["reason"] == "customs inspection"
        assert reasons[0]["count"] == 1

    def test_the_flag_moves_the_rows_to_reasons(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "customs inspection")
        payload = _json(cli("report", "holds", "--by-reason"))
        assert payload["grouped_by"] == "reason"
        row = payload["rows"][0]
        assert row["reason"] == "customs inspection"
        assert row["outstanding"].startswith("$")

    def test_nothing_held_has_no_reason_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "holds", "--by-reason"))
        assert payload["rows"] == []


class TestTradersOf:
    def test_one_row_per_trader(self) -> None:
        rows = holds.traders_of([_line("docs", 3, 100), _line("value", 4, 200)])
        assert len(rows) == 1
        assert rows[0].trader == "ACME"

    def test_the_money_adds_up(self) -> None:
        rows = holds.traders_of([_line("docs", 3, 100), _line("value", 4, 200)])
        assert rows[0].outstanding.cents == 300

    def test_the_oldest_hold_is_carried(self) -> None:
        rows = holds.traders_of([_line("docs", 3, 100), _line("value", 11, 200)])
        assert rows[0].oldest_days == 11

    def test_overdue_holds_are_counted(self) -> None:
        rows = holds.traders_of([_line("docs", 3, 100, overdue=2), _line("value", 4, 200)])
        assert rows[0].overdue == 1

    def test_nothing_held_folds_to_nothing(self) -> None:
        assert holds.traders_of([]) == ()


class TestByTraderFlag:
    def test_the_flag_moves_the_rows_to_traders(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "customs inspection")
        payload = _json(cli("report", "holds", "--by-trader"))
        assert payload["grouped_by"] == "trader"
        assert payload["rows"][0]["trader"] == "ACME"

    def test_both_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "holds", "--by-reason", "--by-trader").code == 2

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli)
        payload = _json(cli("report", "holds"))
        assert isinstance(payload["traders"], list)
