"""The audit trail folded into counts, so an unusual pattern is a row."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.reports import audit_summary
from dutyloom.spec.audit import AuditEvent
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestAuditSummaryCommand:
    def test_a_fresh_database_has_only_the_migration_events(self, cli: Callable[..., CliResult]) -> None:
        payload = _json(cli("audit", "summary"))
        entities = {row["entity"] for row in payload["entities"]}
        assert entities == {"schema"}
        assert payload["events"] == 1
        assert payload["actors"][0]["events"] == 1

    def test_work_shows_up_against_the_actor(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("audit", "summary"))
        assert payload["events"] > 0
        actors = {row["actor"] for row in payload["actors"]}
        assert "tester" in actors

    def test_the_entities_are_counted_by_type(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("audit", "summary"))
        entities = {row["entity"] for row in payload["entities"]}
        assert "declaration" in entities

    def test_the_biggest_actor_comes_first(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("audit", "summary"))
        counts = [row["events"] for row in payload["actors"]]
        assert counts == sorted(counts, reverse=True)

    def test_the_limit_keeps_the_top_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("audit", "summary", "--limit", "1"))
        assert len(payload["actors"]) <= 1
        assert len(payload["entities"]) <= 1

    def test_a_window_before_the_work_reads_zero(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("audit", "summary", "--until", "2020-01-01T00:00:00+00:00"))
        assert payload["events"] == 0

    def test_the_limit_has_to_be_positive(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("audit", "summary", "--limit", "0").code == 2

    def test_a_bad_instant_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("audit", "summary", "--since", "not-an-instant").code == 2


class TestAuditSummaryTotals:
    def test_the_actor_counts_add_up_to_the_events(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        summary = audit_summary.build(repos)
        assert summary.events == sum(row.events for row in summary.actors)
        assert summary.events == sum(row.events for row in summary.entities)

    def test_a_window_is_carried_back_in_the_answer(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        from datetime import datetime

        from dutyloom.clock import UTC

        since = datetime(2020, 1, 1, tzinfo=UTC)
        summary = audit_summary.build(repos, since=since)
        payload = summary.to_dict()
        assert payload["since"] == since.isoformat()
        assert payload["until"] == ""


def _event(day: int, action: str = "transition", actor: str = "tester") -> AuditEvent:
    return AuditEvent(
        id=f"AUD-{day}-{action}-{actor}",
        entity="declaration",
        entity_id="DECL-1",
        action=action,
        actor=actor,
        at=datetime(2026, 3, day, 10, tzinfo=UTC),
        payload={},
    )


class TestByDay:
    def test_one_row_per_calendar_day(self) -> None:
        rows = audit_summary.by_day([_event(2), _event(2), _event(3)])
        assert [row.day for row in rows] == [date(2026, 3, 2), date(2026, 3, 3)]

    def test_the_days_come_oldest_first(self) -> None:
        rows = audit_summary.by_day([_event(5), _event(1)])
        assert rows[0].day < rows[-1].day

    def test_the_actors_of_a_day_are_counted_once(self) -> None:
        events = [_event(2, actor="amy"), _event(2, actor="amy"), _event(2, "create", "omar")]
        rows = audit_summary.by_day(events)
        assert rows[0].actors == 2

    def test_the_busiest_action_names_the_day(self) -> None:
        rows = audit_summary.by_day([_event(2, "create"), _event(2, "create"), _event(2, "transition")])
        assert rows[0].busiest_action == "create"

    def test_a_tie_breaks_alphabetically(self) -> None:
        rows = audit_summary.by_day([_event(2, "transition"), _event(2, "create")])
        assert rows[0].busiest_action == "create"

    def test_nothing_recorded_is_no_days(self) -> None:
        assert audit_summary.by_day([]) == ()


class TestByDayFlag:
    def test_the_flag_shows_the_days(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("audit", "summary", "--by-day"))
        assert payload["rows"]
        assert payload["rows"][0]["events"] > 0

    def test_the_days_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("audit", "summary"))
        assert isinstance(payload["days"], list)


class TestByAction:
    def test_one_row_per_action(self) -> None:
        rows = audit_summary.by_action([_event(2, "create"), _event(2, "transition")])
        assert {row.action for row in rows} == {"create", "transition"}

    def test_the_most_frequent_action_leads(self) -> None:
        rows = audit_summary.by_action([_event(2, "create"), _event(3, "create"), _event(2, "transition")])
        assert rows[0].action == "create"
        assert rows[0].events == 2

    def test_the_entity_types_are_counted_once(self) -> None:
        rows = audit_summary.by_action([_event(2, "create"), _event(3, "create")])
        assert rows[0].entities == 1

    def test_the_list_can_be_trimmed(self) -> None:
        events = [_event(2, "a"), _event(3, "b"), _event(4, "c")]
        assert len(audit_summary.by_action(events, limit=2)) == 2

    def test_nothing_recorded_is_no_actions(self) -> None:
        assert audit_summary.by_action([]) == ()


class TestByActionFlag:
    def test_the_flag_shows_the_actions(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("audit", "summary", "--by-action"))
        assert payload["rows"]
        assert "action" in payload["rows"][0]

    def test_both_views_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("audit", "summary", "--by-day", "--by-action").code == 2

    def test_the_actions_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("audit", "summary"))
        assert isinstance(payload["actions"], list)
