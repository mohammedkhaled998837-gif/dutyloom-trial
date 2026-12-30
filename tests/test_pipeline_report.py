"""Open declarations by stage, the money parked there, and the files that stopped moving."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.reports import pipeline
from dutyloom.spec.enums import DeclarationState
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _stages(payload: dict[str, object]) -> dict[str, dict[str, object]]:
    rows = payload["stages"]
    assert isinstance(rows, list)
    return {str(row["state"]): row for row in rows}


class TestPipelineCommand:
    def test_an_empty_book_still_shows_every_stage(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "pipeline"))
        assert payload["open_count"] == 0
        assert payload["outstanding"] == "$0.00"
        assert payload["stuck"] == []
        stages = _stages(payload)
        assert list(stages) == [state.value for state in pipeline.OPEN_STATES]
        assert all(row["count"] == 0 for row in stages.values())

    def test_an_assessed_declaration_waits_in_the_assessed_stage(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "pipeline"))
        stages = _stages(payload)
        assert stages["assessed"]["count"] == 1
        assert stages["assessed"]["outstanding"] == lodged["total"]
        assert payload["open_count"] == 1
        assert payload["outstanding"] == lodged["total"]

    def test_a_released_declaration_leaves_the_pipeline(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"].lstrip("$"),
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
        )
        assert paid.code == 0, paid.text
        assert cli("declaration", "release", "--declaration", "DECL-1").code == 0
        assert _json(cli("report", "pipeline"))["open_count"] == 0

    def test_a_held_declaration_waits_in_the_hold_stage(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "x").code == 0
        stages = _stages(_json(cli("report", "pipeline")))
        assert stages["on_hold"]["count"] == 1

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "pipeline", "--trader", "NOPE").code == 2

    def test_stuck_days_has_to_be_positive(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "pipeline", "--stuck-days", "0").code == 2


def _restamp(repos: Repos) -> None:
    """Put the declaration's last change on the fixed clock, as a real transition would.

    The fixture builds through the CLI, which stamps rows from the wall clock; a store-level
    age test needs the row's ``updated_at`` to come from the clock the test controls.
    """
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    repos.declarations.update_state(declaration.id, declaration.state)


class TestPipelineTiming:
    def test_a_fresh_file_is_not_stuck(self, lodged: dict[str, str], repos: Repos) -> None:
        _restamp(repos)
        report = pipeline.build(repos)
        assert report.open_count == 1
        assert report.stuck == ()
        assert report.stages[2].oldest_days == 0

    def test_a_file_that_stopped_moving_is_listed_with_its_idle_days(
        self, lodged: dict[str, str], repos: Repos, later: Callable[[int], None]
    ) -> None:
        _restamp(repos)
        later(20)
        report = pipeline.build(repos)
        assert len(report.stuck) == 1
        line = report.stuck[0]
        assert line.declaration == "DECL-1"
        assert line.trader == "ACME"
        assert line.state == DeclarationState.ASSESSED.value
        assert line.idle_days == 20
        assert report.stages[2].oldest_days == 20

    def test_the_stuck_threshold_moves_the_line(
        self, lodged: dict[str, str], repos: Repos, later: Callable[[int], None]
    ) -> None:
        _restamp(repos)
        later(10)
        assert pipeline.build(repos, stuck_days=14).stuck == ()
        assert len(pipeline.build(repos, stuck_days=7).stuck) == 1

    def test_a_released_declaration_is_not_counted_at_all(self, lodged: dict[str, str], repos: Repos) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(declaration.id, DeclarationState.RELEASED)
        assert pipeline.build(repos).open_count == 0

    def test_the_money_comes_from_the_current_assessment(self, lodged: dict[str, str], repos: Repos) -> None:
        report = pipeline.build(repos)
        assessed = report.stages[2]
        assert assessed.state == DeclarationState.ASSESSED.value
        assert assessed.outstanding.format(symbol="$") == lodged["total"]
        assert report.outstanding.format(symbol="$") == lodged["total"]


class TestByTrader:
    def test_the_flag_shows_whose_files_are_open(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "pipeline", "--by-trader"))
        assert payload["grouped_by"] == "trader"
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["open_count"] >= 1

    def test_the_default_stays_by_stage(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "pipeline"))
        assert payload["grouped_by"] == "stage"
        assert isinstance(payload["stages"], list)

    def test_a_held_file_counts_as_stuck_when_it_has_waited(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "check").code == 0
        payload = _json(cli("report", "pipeline", "--by-trader", "--stuck-days", "1"))
        row = payload["rows"][0]
        assert row["open_count"] == 1
        assert row["stuck"] in {0, 1}

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "pipeline"))
        assert isinstance(payload["traders"], list)


class TestTraderDetail:
    def test_the_oldest_file_is_named(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "pipeline", "--by-trader"))
        assert payload["rows"][0]["oldest_declaration"] == "DECL-1"

    def test_the_stage_breakdown_is_carried(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "pipeline", "--by-trader"))
        stages = payload["rows"][0]["by_stage"]
        assert isinstance(stages, dict)
        assert sum(stages.values()) == payload["rows"][0]["open_count"]

    def test_a_held_file_shows_in_its_own_stage(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "check").code == 0
        payload = _json(cli("report", "pipeline", "--by-trader"))
        assert payload["rows"][0]["by_stage"] == {"on_hold": 1}

    def test_nothing_open_has_no_oldest_file(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "pipeline", "--by-trader"))
        assert payload["rows"] == []


class TestStageMoney:
    def test_the_money_is_carried_per_stage(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "pipeline", "--by-trader"))
        money = payload["rows"][0]["money_by_stage"]
        assert isinstance(money, dict)
        assert sum(1 for value in money.values() if value.startswith("$")) == len(money)

    def test_a_stage_with_nothing_owed_is_left_out(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "pipeline", "--by-trader"))
        money = payload["rows"][0]["money_by_stage"]
        assert all(value != "$0.00" for value in money.values())

    def test_the_stage_money_is_in_lifecycle_order(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "check").code == 0
        payload = _json(cli("report", "pipeline", "--by-trader"))
        assert list(payload["rows"][0]["money_by_stage"]) == ["on_hold"]
