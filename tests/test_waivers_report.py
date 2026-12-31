"""Every interest waiver, standing or lapsed, and the money it holds back."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.rates import Rate
from dutyloom.reports import waivers
from dutyloom.spec.enums import DeclarationState
from tests.conftest import CliResult
from tests.desk_day import desk_now

NOW = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _late(repos: Repos) -> None:
    """A balance that has been late for a year, at a rate that makes it worth money."""
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    repos.declarations.update_state(
        declaration.id, DeclarationState.ASSESSED, lodged_at="2025-01-01T00:00:00+00:00"
    )
    repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)


class TestWaiverReportCommand:
    def test_no_waivers_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "waivers"))
        assert payload["count"] == 0
        assert payload["standing"] == 0
        assert payload["held_back"] == "$0.00"
        assert payload["rows"] == []

    def test_a_standing_waiver_is_listed_with_its_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        payload = _json(cli("report", "waivers"))
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["reason"] == "goodwill"
        assert row["state"] == waivers.STANDING
        assert payload["standing"] == 1
        assert payload["count"] == 1

    def test_a_revoked_waiver_stays_on_the_record(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        assert (
            cli(
                "declaration",
                "revoke-interest-waiver",
                "--declaration",
                "DECL-1",
                "--reason",
                "wrong file",
            ).code
            == 0
        )
        payload = _json(cli("report", "waivers"))
        assert payload["revoked"] == 1
        assert payload["standing"] == 0
        assert payload["rows"][0]["state"] == waivers.REVOKED

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "waivers", "--trader", "NOPE").code == 2


class TestWaiverMoney:
    def test_a_standing_waiver_holds_back_the_interest(self, lodged: dict[str, str], repos: Repos) -> None:
        _late(repos)
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        repos.waivers.waive(
            declaration_id=declaration.id,
            assessment_id=assessment.id,
            reason="goodwill",
            actor="tester",
        )
        report = waivers.build(repos)
        assert report.held_back.cents > 0
        assert report.lines[0].held_back.cents == report.held_back.cents

    def test_a_lapsed_waiver_is_reported_as_expired(
        self, lodged: dict[str, str], repos: Repos, later: Callable[[int], None]
    ) -> None:
        _late(repos)
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        repos.waivers.waive(
            declaration_id=declaration.id,
            assessment_id=assessment.id,
            reason="goodwill",
            actor="tester",
            expires_on=repos.session.clock.now().date(),
        )
        later(2)
        report = waivers.build(repos)
        assert report.expired == 1
        assert report.standing == 0

    def test_state_of_reads_the_day_it_is_given(self) -> None:
        from dutyloom.store.waivers_repo import InterestWaiver

        today = desk_now().date()
        waiver = InterestWaiver(
            id="wvr_1",
            declaration_id="dcl_1",
            assessment_id="asm_1",
            reason="goodwill",
            waived_at=desk_now(),
            waived_by="tester",
            expires_on=today + timedelta(days=1),
        )
        assert waivers.state_of(waiver, today) == waivers.STANDING
        assert waivers.state_of(waiver, today + timedelta(days=2)) == waivers.EXPIRED

    def test_the_trader_view_adds_the_decisions_up(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        payload = _json(cli("report", "waivers", "--by-trader"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["standing"] == 1
        assert row["expired"] == 0
        assert row["held_back"] == payload["held_back"]

    def test_the_two_views_agree_on_the_total(self, lodged: dict[str, str], repos: Repos) -> None:
        _late(repos)
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        repos.waivers.waive(
            declaration_id=declaration.id,
            assessment_id=assessment.id,
            reason="goodwill",
            actor="tester",
        )
        report = waivers.build(repos)
        assert report.by_trader[0].held_back.cents == report.held_back.cents


def _line(reason: str, actor: str, state: str = waivers.STANDING, held_back: int = 100) -> waivers.WaiverLine:
    return waivers.WaiverLine(
        declaration="DECL-1",
        trader="ACME",
        reason=reason,
        waived_by=actor,
        waived_at=datetime(2026, 3, 2, tzinfo=UTC),
        expires_on=None,
        state=state,
        held_back=Money(held_back),
    )


class TestByReason:
    def test_the_same_ground_written_twice_is_one_row(self) -> None:
        report = waivers.WaiverReport(lines=(_line("Goodwill", "amy"), _line("goodwill", "amy")), as_of=NOW)
        rows = report.by_reason
        assert len(rows) == 1
        assert rows[0].count == 2

    def test_only_standing_decisions_cost_anything(self) -> None:
        report = waivers.WaiverReport(
            lines=(_line("goodwill", "amy", waivers.EXPIRED), _line("goodwill", "amy")),
            as_of=NOW,
        )
        assert report.by_reason[0].standing == 1
        assert report.by_reason[0].held_back.cents == 100

    def test_the_costliest_ground_leads(self) -> None:
        report = waivers.WaiverReport(
            lines=(_line("small", "amy", held_back=10), _line("large", "amy", held_back=900)),
            as_of=NOW,
        )
        assert [row.reason for row in report.by_reason] == ["large", "small"]


class TestByAuthority:
    def test_the_decisions_are_folded_by_actor(self) -> None:
        report = waivers.WaiverReport(
            lines=(_line("a", "amy"), _line("b", "amy"), _line("c", "omar")), as_of=NOW
        )
        rows = report.by_authority
        assert rows[0].waived_by == "amy"
        assert rows[0].count == 2

    def test_the_actor_holding_back_most_leads(self) -> None:
        report = waivers.WaiverReport(
            lines=(_line("a", "amy", held_back=10), _line("b", "omar", held_back=900)),
            as_of=NOW,
        )
        assert report.by_authority[0].waived_by == "omar"


class TestGroupingFlags:
    def test_by_reason_moves_the_rows(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill")
        payload = _json(cli("report", "waivers", "--by-reason"))
        assert payload["grouped_by"] == "reason"
        assert payload["rows"][0]["reason"] == "goodwill"

    def test_by_authority_moves_the_rows(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill")
        payload = _json(cli("report", "waivers", "--by-authority"))
        assert payload["grouped_by"] == "authority"
        assert payload["rows"][0]["waived_by"] == "tester"

    def test_two_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "waivers", "--by-reason", "--by-authority").code == 2

    def test_the_default_lists_each_decision(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill")
        payload = _json(cli("report", "waivers"))
        assert payload["grouped_by"] == "waiver"
        assert payload["rows"][0]["declaration"] == "DECL-1"


class TestByMonth:
    def test_one_row_per_month(self) -> None:
        rows = waivers.by_month([_line("a", "amy"), _line("b", "amy")])
        assert len(rows) == 1
        assert rows[0].month == "2026-03"

    def test_only_standing_decisions_cost_anything(self) -> None:
        rows = waivers.by_month([_line("a", "amy", waivers.EXPIRED), _line("b", "amy")])
        assert rows[0].count == 2
        assert rows[0].standing == 1
        assert rows[0].held_back.cents == 100

    def test_the_months_run_oldest_first(self) -> None:
        early = waivers.WaiverLine(
            declaration="DECL-1",
            trader="ACME",
            reason="goodwill",
            waived_by="amy",
            waived_at=datetime(2026, 1, 5, tzinfo=UTC),
            expires_on=None,
            state=waivers.STANDING,
            held_back=Money(100),
        )
        rows = waivers.by_month([_line("a", "amy"), early])
        assert [row.month for row in rows] == ["2026-01", "2026-03"]

    def test_nothing_waived_folds_to_nothing(self) -> None:
        assert waivers.by_month([]) == ()


class TestByMonthFlag:
    def test_the_flag_moves_the_rows_to_months(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill")
        payload = _json(cli("report", "waivers", "--by-month"))
        assert payload["grouped_by"] == "month"
        assert payload["rows"][0]["count"] == 1

    def test_the_months_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "waivers"))
        assert isinstance(payload["months"], list)

    def test_two_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "waivers", "--by-month", "--by-reason").code == 2
