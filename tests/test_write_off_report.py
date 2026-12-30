"""What was abandoned in a month, and what came back for an older debt."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.clock import SystemClock
from dutyloom.money import Money
from dutyloom.reports import write_offs
from tests.conftest import CliResult


def _month() -> str:
    """The month the CLI's own clock is in: the write-off dates come from it."""
    today = SystemClock().now().date()
    return f"{today.year:04d}-{today.month:02d}"


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _write_off(cli: Callable[..., CliResult], amount: str, declaration: str = "DECL-1") -> None:
    assert (
        cli(
            "declaration",
            "write-off",
            "--declaration",
            declaration,
            "--amount",
            amount,
            "--reason",
            "customer gone",
        ).code
        == 0
    )


def _recover(cli: Callable[..., CliResult], amount: str, declaration: str = "DECL-1") -> CliResult:
    return cli(
        "declaration",
        "recover",
        "--declaration",
        declaration,
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        "2026-12-28T10:00:00+00:00",
    )


class TestEmpty:
    def test_a_month_with_nothing_abandoned_reads_zero(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "write-offs", "--month", "2020-01"))
        assert payload["written_off"] == "$0.00"
        assert payload["recovered"] == "$0.00"
        assert payload["written_count"] == 0
        assert payload["rows"] == []

    def test_a_month_that_does_not_parse_is_refused(self, cli: Callable[..., CliResult]) -> None:
        assert cli("report", "write-offs", "--month", "2026-13").code == 2

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "write-offs", "--month", _month(), "--trader", "NOPE").code == 2


class TestAbandonedInTheMonth:
    def test_a_write_off_shows_in_the_month_it_happened(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "write-offs", "--month", _month()))
        assert payload["written_off"] == "$100.00"
        assert payload["written_count"] == 1
        assert payload["net"] == "$100.00"
        rows = payload["rows"]
        assert rows[0]["trader"] == "ACME"
        assert rows[0]["still_abandoned"] == "$100.00"

    def test_another_month_does_not_carry_this_abandonment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "write-offs", "--month", "2020-01"))
        assert payload["written_off"] == "$0.00"
        assert payload["rows"] == []

    def test_one_traders_abandonment_can_be_read_alone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli(
                "trader",
                "add",
                "--code",
                "OTHER",
                "--name",
                "Other Imports",
            ).code
            == 0
        )
        _write_off(cli, "100.00")
        payload = _json(cli("report", "write-offs", "--month", _month(), "--trader", "OTHER"))
        assert payload["written_off"] == "$0.00"
        assert payload["rows"] == []


class TestRecovery:
    def test_a_recovery_shows_in_the_month_it_came_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert _recover(cli, "100.00").code == 0
        payload = _json(cli("report", "write-offs", "--month", _month()))
        assert payload["recovered"] == "$100.00"
        assert payload["recovered_count"] == 1
        # The abandonment is still this month's decision; the money is this month's
        # surprise. They are reported apart, and the net is the only place they meet.
        assert payload["written_off"] == "$100.00"
        assert payload["net"] == "$0.00"

    def test_a_partial_recovery_leaves_the_rest_abandoned(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert _recover(cli, "40.00").code == 0
        payload = _json(cli("report", "write-offs", "--month", _month()))
        rows = payload["rows"]
        assert rows[0]["recovered"] == "$40.00"
        assert rows[0]["still_abandoned"] == "$60.00"
        assert payload["net"] == "$60.00"


class TestOnTheMonthClose:
    def test_a_month_close_carries_what_was_abandoned_and_what_came_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert _recover(cli, "40.00").code == 0
        payload = _json(cli("report", "month-close", "--month", _month()))
        assert payload["written_off"]["total"] == "$100.00"
        assert payload["written_off"]["count"] == 1
        assert payload["recovered"]["total"] == "$40.00"
        assert payload["recovered"]["count"] == 1


class TestAgingAndAbandonment:
    def test_a_written_off_declaration_leaves_the_aging_report(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, lodged["total"])
        payload = _json(cli("report", "aging"))
        assert payload["rows"] == []
        assert payload["total_outstanding"] == "$0.00"

    def test_the_abandoned_row_can_be_asked_for(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, lodged["total"])
        payload = _json(cli("report", "aging", "--include-abandoned"))
        rows = payload["rows"]
        assert rows[0]["written_off"] == lodged["total"]
        assert rows[0]["balance"] == "$0.00"
        assert payload["total_outstanding"] == "$0.00"


class TestOnTheActionList:
    def test_credit_beside_an_abandoned_debt_asks_for_a_person(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "500.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
            "--no-allocate",
        )
        payload = _json(cli("report", "actions"))
        kinds = [row["kind"] for row in payload["rows"]]
        assert "credit_beside_abandoned_debt" in kinds

    def test_no_credit_means_no_action(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "actions"))
        kinds = [row["kind"] for row in payload["rows"]]
        assert "credit_beside_abandoned_debt" not in kinds


class TestReasonOf:
    """Two decisions typed differently are one reason; a blank reason is still a row."""

    def test_case_and_whitespace_fold_together(self) -> None:
        assert write_offs.reason_of("Customer  Gone ") == write_offs.reason_of("customer gone")

    def test_a_missing_reason_has_its_own_key(self) -> None:
        assert write_offs.reason_of(None) == write_offs.UNSTATED
        assert write_offs.reason_of("   ") == write_offs.UNSTATED

    def test_the_words_themselves_are_kept(self) -> None:
        assert write_offs.reason_of("Customer went bankrupt") == "customer went bankrupt"


class _Row:
    """The part of a write-off record the reason fold reads."""

    def __init__(self, reason: str | None, cents: int, trader_id: str = "TR-1") -> None:
        self.reason = reason
        self.amount = Money(cents)
        self.trader_id = trader_id


class TestReasonsOf:
    def test_the_same_reason_written_twice_is_one_line(self) -> None:
        rows = [_Row("Customer gone", 1_000), _Row("customer  gone", 2_000)]
        lines = write_offs.reasons_of(rows, Money(3_000))
        assert len(lines) == 1
        assert lines[0].count == 2
        assert lines[0].written_off.cents == 3_000

    def test_the_biggest_reason_comes_first(self) -> None:
        rows = [_Row("small", 100), _Row("large", 9_900)]
        lines = write_offs.reasons_of(rows, Money(10_000))
        assert [line.reason for line in lines] == ["large", "small"]

    def test_the_share_is_in_basis_points(self) -> None:
        rows = [_Row("half", 5_000), _Row("other", 5_000)]
        lines = write_offs.reasons_of(rows, Money(10_000))
        assert [line.share_bp for line in lines] == [5_000, 5_000]

    def test_no_money_means_no_share(self) -> None:
        assert write_offs.reasons_of([], Money.zero()) == ()

    def test_the_display_keeps_the_first_spelling(self) -> None:
        rows = [_Row("Customer Gone", 100), _Row("customer gone", 100)]
        lines = write_offs.reasons_of(rows, Money(200))
        assert lines[0].reason == "Customer Gone"

    def test_a_reason_counts_the_traders_it_hit(self) -> None:
        rows = [_Row("gone", 100, "TR-1"), _Row("gone", 100, "TR-2"), _Row("gone", 100, "TR-1")]
        lines = write_offs.reasons_of(rows, Money(300))
        assert lines[0].traders == 2


class TestByReason:
    def test_the_report_carries_the_reasons_by_default(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "write-offs", "--month", _month()))
        assert payload["grouped_by"] == "trader"
        reasons = payload["reasons"]
        assert isinstance(reasons, list)
        assert reasons[0]["reason"] == "customer gone"
        assert reasons[0]["count"] == 1

    def test_the_flag_moves_the_rows_to_reasons(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "write-offs", "--month", _month(), "--by-reason"))
        assert payload["grouped_by"] == "reason"
        row = payload["rows"][0]
        assert row["reason"] == "customer gone"
        assert row["written_off"] == "$100.00"
        assert row["share_bp"] == 10_000

    def test_an_empty_month_has_no_reason_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "write-offs", "--month", "2020-01", "--by-reason"))
        assert payload["rows"] == []
        assert payload["reasons"] == []


class TestReasonFilter:
    def test_a_reason_matches_through_the_same_fold(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "write-offs", "--month", _month(), "--reason", "Customer  GONE"))
        assert payload["written_off"] == "$100.00"
        assert payload["reason"] == "Customer  GONE"

    def test_another_reason_reads_zero(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "write-offs", "--month", _month(), "--reason", "theft"))
        assert payload["written_off"] == "$0.00"
        assert payload["written_count"] == 0

    def test_the_filter_and_the_grouping_work_together(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "250.00")
        payload = _json(
            cli(
                "report",
                "write-offs",
                "--month",
                _month(),
                "--reason",
                "customer gone",
                "--by-reason",
            )
        )
        assert payload["grouped_by"] == "reason"
        assert payload["rows"][0]["written_off"] == "$250.00"
        assert payload["rows"][0]["share_bp"] == 10_000
