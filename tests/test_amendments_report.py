"""Declarations assessed more than once, and how far the duty moved."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import amendments
from dutyloom.spec.audit import AuditEvent
from tests.conftest import CliResult

NOW = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _amend(cli: Callable[..., CliResult], number: str = "DECL-1") -> None:
    """Amend, add a line, then lodge and assess again: a real second version."""
    assert cli("declaration", "amend", "--declaration", number, "--reason", "invoice corrected").code == 0
    assert (
        cli(
            "declaration",
            "add-line",
            "--declaration",
            number,
            "--heading",
            "8471.30",
            "--description",
            "Extra laptops",
            "--quantity",
            "10",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        ).code
        == 0
    )
    assert cli("declaration", "lodge", "--declaration", number).code == 0
    assert cli("declaration", "assess", "--declaration", number).code == 0


class TestAmendmentsCommand:
    def test_a_single_assessment_is_not_an_amendment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "amendments"))
        assert payload["amended"] == 0
        assert payload["rows"] == []
        assert payload["net_delta"] == "$0.00"

    def test_a_second_assessment_shows_the_movement(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend(cli)
        payload = _json(cli("report", "amendments"))
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["versions"] == 2
        assert row["first_total"] == lodged["total"]
        assert row["current_total"] != lodged["total"]
        assert row["increased"] is True
        assert payload["amended"] == 1
        assert payload["increased"] == 1
        assert payload["net_delta"] == row["delta"]

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "amendments", "--trader", "NOPE").code == 2

    def test_biggest_has_to_be_positive(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "amendments", "--biggest", "0").code == 2


class TestAmendmentArithmetic:
    def _line(self, first: int, current: int) -> amendments.AmendmentLine:
        from datetime import datetime

        from dutyloom.clock import UTC
        from dutyloom.money import Money

        return amendments.AmendmentLine(
            declaration="DECL-1",
            trader="ACME",
            versions=2,
            first_total=Money(first),
            current_total=Money(current),
            last_assessed_at=datetime(2026, 3, 9, tzinfo=UTC),
        )

    def test_a_higher_second_assessment_increased(self) -> None:
        line = self._line(10_000, 12_500)
        assert line.delta.cents == 2_500
        assert line.increased is True
        assert line.to_dict()["delta"] == "$25.00"

    def test_a_lower_second_assessment_is_not_an_increase(self) -> None:
        line = self._line(10_000, 7_500)
        assert line.delta.cents == -2_500
        assert line.increased is False
        assert line.to_dict()["delta"] == "-$25.00"

    def test_the_counters_separate_up_down_and_flat(self) -> None:
        from datetime import datetime

        from dutyloom.clock import UTC

        lines = (self._line(1_000, 2_000), self._line(3_000, 2_000), self._line(500, 500))
        report = amendments.AmendmentReport(
            lines=lines, amended=len(lines), as_of=datetime(2026, 3, 9, tzinfo=UTC)
        )
        assert report.increased == 1
        assert report.decreased == 1
        assert report.unchanged == 1
        assert report.net_delta.cents == 0

    def test_an_unamended_book_reports_nothing(self, lodged: dict[str, str], repos: Repos) -> None:
        report = amendments.build(repos, biggest=1)
        assert report.amended == 0
        assert report.lines == ()


def _line(delta_cents: int, trader: str = "ACME", first: int = 1_000) -> amendments.AmendmentLine:
    return amendments.AmendmentLine(
        declaration=f"DECL-{delta_cents}",
        trader=trader,
        versions=2,
        first_total=Money(first),
        current_total=Money(first + delta_cents),
        last_assessed_at=datetime(2026, 3, 2, tzinfo=UTC),
    )


class TestByTraderFold:
    def test_one_row_per_trader(self) -> None:
        report = amendments.AmendmentReport(
            lines=(_line(100), _line(200), _line(300, "BETA")), amended=3, as_of=NOW
        )
        rows = report.by_trader
        assert {row.trader for row in rows} == {"ACME", "BETA"}

    def test_the_trader_with_more_amendments_leads(self) -> None:
        report = amendments.AmendmentReport(
            lines=(_line(100), _line(200), _line(300, "BETA")), amended=3, as_of=NOW
        )
        assert report.by_trader[0].trader == "ACME"

    def test_the_net_delta_adds_up(self) -> None:
        report = amendments.AmendmentReport(lines=(_line(100), _line(-40)), amended=2, as_of=NOW)
        assert report.by_trader[0].net_delta.cents == 60

    def test_the_worst_movement_keeps_its_sign(self) -> None:
        report = amendments.AmendmentReport(lines=(_line(-900), _line(100)), amended=2, as_of=NOW)
        assert report.by_trader[0].worst_delta.cents == -900

    def test_increases_and_decreases_are_counted_apart(self) -> None:
        report = amendments.AmendmentReport(lines=(_line(-900), _line(100)), amended=2, as_of=NOW)
        row = report.by_trader[0]
        assert (row.increased, row.decreased) == (1, 1)

    def test_nothing_amended_folds_to_nothing(self) -> None:
        report = amendments.AmendmentReport(lines=(), amended=0, as_of=NOW)
        assert report.by_trader == ()


class TestByTraderFlag:
    def test_the_flag_moves_the_rows_to_traders(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend(cli)
        cli("declaration", "assess", "--declaration", "DECL-1")
        payload = _json(cli("report", "amendments", "--by-trader"))
        assert payload["grouped_by"] == "trader"
        assert payload["rows"][0]["trader"] == "ACME"

    def test_the_default_lists_each_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend(cli)
        cli("declaration", "assess", "--declaration", "DECL-1")
        payload = _json(cli("report", "amendments"))
        assert payload["grouped_by"] == "declaration"
        assert payload["rows"][0]["declaration"] == "DECL-1"

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend(cli)
        cli("declaration", "assess", "--declaration", "DECL-1")
        payload = _json(cli("report", "amendments"))
        assert isinstance(payload["traders"], list)


def _event(reason: str | None, entity_id: str = "DECL-1", day: int = 2) -> AuditEvent:
    return AuditEvent(
        id=f"AUD-{reason}-{day}",
        entity="declaration",
        entity_id=entity_id,
        action="amended",
        actor="tester",
        at=datetime(2026, 3, day, tzinfo=UTC),
        payload={"reason": reason} if reason is not None else {},
    )


class TestReasonsOf:
    def test_the_same_reason_written_twice_is_one_row(self) -> None:
        rows = amendments.reasons_of([_event("Invoice  corrected"), _event("invoice corrected")])
        assert len(rows) == 1
        assert rows[0].count == 2

    def test_declarations_are_counted_distinctly(self) -> None:
        rows = amendments.reasons_of(
            [_event("fixed", "DECL-1", 2), _event("fixed", "DECL-1", 3), _event("fixed", "DECL-2")]
        )
        assert rows[0].count == 3
        assert rows[0].declarations == 2

    def test_the_latest_use_is_carried(self) -> None:
        rows = amendments.reasons_of([_event("fixed", day=2), _event("fixed", day=9)])
        assert rows[0].last_at == datetime(2026, 3, 9, tzinfo=UTC)

    def test_a_missing_reason_keeps_a_row(self) -> None:
        rows = amendments.reasons_of([_event(None)])
        assert rows[0].reason == "unstated"

    def test_the_most_used_reason_leads(self) -> None:
        rows = amendments.reasons_of([_event("a"), _event("a"), _event("b")])
        assert rows[0].reason == "a"

    def test_nothing_amended_folds_to_nothing(self) -> None:
        assert amendments.reasons_of([]) == ()


class TestByReasonFlag:
    def test_the_flag_moves_the_rows_to_reasons(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend(cli)
        cli("declaration", "assess", "--declaration", "DECL-1")
        payload = _json(cli("report", "amendments", "--by-reason"))
        assert payload["grouped_by"] == "reason"
        assert payload["rows"][0]["reason"] == "invoice corrected"

    def test_two_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "amendments", "--by-trader", "--by-reason").code == 2

    def test_the_reasons_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _amend(cli)
        cli("declaration", "assess", "--declaration", "DECL-1")
        payload = _json(cli("report", "amendments"))
        assert isinstance(payload["reasons"], list)
