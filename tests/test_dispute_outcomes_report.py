"""``report dispute-outcomes``: how the closed arguments ended.

``report disputes`` only ever showed what is still open, so a settled case vanished the
moment it was settled and the pattern behind a client's arguments went with it. These
tests pin the fold: one row per way of ending, the age measured from open to settled, and
a withdrawal kept apart from a case that was upheld.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.reports import dispute_outcomes
from dutyloom.spec.disputes import Dispute
from dutyloom.spec.enums import DisputeState
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _open(cli: Callable[..., CliResult], reason: str = "value disagreed") -> str:
    opened = cli("dispute", "open", "--declaration", "DECL-1", "--reason", reason)
    assert opened.code == 0, opened.text
    return str(opened.first()["id"])


def _settle(cli: Callable[..., CliResult], dispute_id: str, resolution: str, withdrawn: bool = False) -> None:
    args = ["dispute", "settle", "--dispute", dispute_id, "--resolution", resolution]
    if withdrawn:
        args.append("--withdrawn")
    settled = cli(*args)
    assert settled.code == 0, settled.text


def _dispute(
    state: DisputeState,
    resolution: str | None,
    opened_at: datetime,
    resolved_at: datetime | None,
) -> Dispute:
    return Dispute(
        id="DSP-1",
        assessment_id="AS-1",
        trader_id="TR-1",
        reason="value disagreed",
        state=state,
        opened_at=opened_at,
        opened_by="tester",
        resolved_at=resolved_at,
        resolution=resolution,
    )


BASE = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)


class TestFold:
    def test_one_row_per_way_of_ending(self) -> None:
        settled = [
            (_dispute(DisputeState.RESOLVED, "rate corrected", BASE, BASE + timedelta(days=4)), Money(100)),
            (
                _dispute(DisputeState.WITHDRAWN, "client withdrew", BASE, BASE + timedelta(days=2)),
                Money(200),
            ),
        ]
        rows = dispute_outcomes.fold(settled)
        assert {row.state for row in rows} == {"resolved", "withdrawn"}
        assert len(rows) == 2

    def test_the_age_is_measured_open_to_settled(self) -> None:
        settled = [
            (_dispute(DisputeState.RESOLVED, "rate corrected", BASE, BASE + timedelta(days=9)), Money(0))
        ]
        row = dispute_outcomes.fold(settled)[0]
        assert row.mean_days == 9
        assert row.oldest_days == 9

    def test_the_mean_is_taken_per_outcome(self) -> None:
        settled = [
            (_dispute(DisputeState.RESOLVED, "rate corrected", BASE, BASE + timedelta(days=2)), Money(0)),
            (_dispute(DisputeState.RESOLVED, "rate corrected", BASE, BASE + timedelta(days=8)), Money(0)),
        ]
        row = dispute_outcomes.fold(settled)[0]
        assert row.count == 2
        assert row.mean_days == 5
        assert row.oldest_days == 8

    def test_the_same_words_written_twice_are_one_row(self) -> None:
        settled = [
            (_dispute(DisputeState.RESOLVED, "Rate corrected", BASE, BASE), Money(0)),
            (_dispute(DisputeState.RESOLVED, "rate  corrected", BASE, BASE), Money(0)),
        ]
        assert len(dispute_outcomes.fold(settled)) == 1

    def test_no_words_is_its_own_row(self) -> None:
        settled = [(_dispute(DisputeState.RESOLVED, None, BASE, BASE), Money(0))]
        assert dispute_outcomes.fold(settled)[0].resolution == "unstated"

    def test_a_clock_that_moved_backwards_is_not_negative(self) -> None:
        settled = [
            (_dispute(DisputeState.RESOLVED, "rate corrected", BASE, BASE - timedelta(days=3)), Money(0))
        ]
        assert dispute_outcomes.fold(settled)[0].oldest_days == 0

    def test_the_bigger_count_leads(self) -> None:
        settled = [
            (_dispute(DisputeState.WITHDRAWN, "client withdrew", BASE, BASE), Money(0)),
            (_dispute(DisputeState.RESOLVED, "rate corrected", BASE, BASE), Money(0)),
            (_dispute(DisputeState.RESOLVED, "rate corrected", BASE, BASE), Money(0)),
        ]
        assert dispute_outcomes.fold(settled)[0].state == "resolved"

    def test_nothing_settled_folds_to_nothing(self) -> None:
        assert dispute_outcomes.fold([]) == ()


class TestCommand:
    def test_nothing_settled_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "dispute-outcomes"))
        assert payload["rows"] == []
        assert payload["settled_count"] == 0

    def test_an_open_dispute_is_not_an_outcome(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _open(cli)
        assert _json(cli("report", "dispute-outcomes"))["settled_count"] == 0

    def test_a_resolved_dispute_appears_with_its_words(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        _settle(cli, dispute_id, "rate corrected and the difference refunded")
        payload = _json(cli("report", "dispute-outcomes"))
        assert payload["settled_count"] == 1
        assert payload["rows"][0]["state"] == "resolved"
        assert payload["rows"][0]["resolution"] == "rate corrected and the difference refunded"

    def test_a_withdrawal_is_counted_apart(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        _settle(cli, dispute_id, "client withdrew", withdrawn=True)
        payload = _json(cli("report", "dispute-outcomes"))
        assert payload["withdrawn_count"] == 1
        assert payload["rows"][0]["state"] == "withdrawn"

    def test_the_money_at_stake_is_carried(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        _settle(cli, dispute_id, "rate corrected")
        payload = _json(cli("report", "dispute-outcomes"))
        assert payload["at_stake"].startswith("$")
        assert payload["rows"][0]["at_stake"] == payload["at_stake"]

    def test_a_window_after_the_settlement_leaves_it_out(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        _settle(cli, dispute_id, "rate corrected")
        payload = _json(cli("report", "dispute-outcomes", "--until", "2000-01-01T00:00:00Z"))
        assert payload["settled_count"] == 0

    def test_the_window_is_echoed_back(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(
            cli(
                "report",
                "dispute-outcomes",
                "--since",
                "2026-01-01T00:00:00Z",
                "--until",
                "2026-12-31T00:00:00Z",
            )
        )
        assert payload["since"] == "2026-01-01T00:00:00Z"
