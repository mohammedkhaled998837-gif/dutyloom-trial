"""``report reason-index``: the four free-text fields in one list.

Each table already reports its own reasons, and each is read on a different day, so the same
sentence can be typed into a hold, a void and a write-off before anyone notices. The tests
pin the fold across sources, that the sources are counted apart rather than netted, and that
a reason repeated in one source leads the list.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.clock import parse_instant
from dutyloom.money import Money
from dutyloom.reports import reasons
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _hold(cli: Callable[..., CliResult], reason: str = "customs inspection") -> None:
    assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", reason).code == 0


class TestFold:
    def test_the_same_reason_in_two_sources_stays_two_rows(self) -> None:
        entries = [
            (reasons.HOLDS, "Inspection", Money(100)),
            (reasons.VOIDS, "inspection", Money(200)),
        ]
        rows = reasons.fold(entries)
        assert len(rows) == 2
        assert {row.source for row in rows} == {reasons.HOLDS, reasons.VOIDS}

    def test_the_same_reason_in_one_source_is_one_row(self) -> None:
        entries = [
            (reasons.HOLDS, "Inspection  needed", Money(100)),
            (reasons.HOLDS, "inspection needed", Money(200)),
        ]
        rows = reasons.fold(entries)
        assert len(rows) == 1
        assert rows[0].count == 2
        assert rows[0].amount.cents == 300

    def test_the_most_repeated_reason_leads(self) -> None:
        entries = [
            (reasons.HOLDS, "docs", Money(100)),
            (reasons.HOLDS, "docs", Money(100)),
            (reasons.VOIDS, "value", Money(900)),
        ]
        assert reasons.fold(entries)[0].reason == "docs"

    def test_a_blank_reason_keeps_a_row(self) -> None:
        rows = reasons.fold([(reasons.VOIDS, None, Money(50))])
        assert rows[0].reason == "unstated"
        assert rows[0].amount.cents == 50

    def test_nothing_collected_folds_to_nothing(self) -> None:
        assert reasons.fold([]) == ()


class TestCommand:
    def test_nothing_written_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "reason-index"))
        assert payload["rows"] == []
        assert payload["sources"] == {"hold": 0, "void": 0, "write_off": 0, "dispute": 0}

    def test_a_hold_reason_appears_under_holds(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "customs inspection")
        payload = _json(cli("report", "reason-index"))
        assert payload["sources"]["hold"] == 1
        assert payload["rows"][0]["source"] == "hold"
        assert payload["rows"][0]["reason"] == "customs inspection"

    def test_a_void_and_a_hold_with_the_same_words_are_two_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "customs inspection")
        made = cli(
            "declaration",
            "create",
            "--number",
            "DECL-2",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
        )
        assert made.code == 0, made.text
        voided = cli(
            "declaration",
            "void",
            "--declaration",
            "DECL-2",
            "--reason",
            "customs inspection",
        )
        assert voided.code == 0, voided.text
        payload = _json(cli("report", "reason-index"))
        assert payload["sources"]["hold"] == 1
        assert payload["sources"]["void"] == 1
        assert len(payload["rows"]) == 2

    def test_the_window_narrows_the_holds(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli)
        payload = _json(cli("report", "reason-index", "--until", "2000-01-01T00:00:00Z"))
        assert payload["sources"]["hold"] == 0
        assert parse_instant(payload["until"]) == parse_instant("2000-01-01T00:00:00Z")
