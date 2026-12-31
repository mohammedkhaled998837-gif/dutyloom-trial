"""Refund claims by state, and the money that has not gone back yet."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.reports import refunds
from dutyloom.spec.enums import RefundState
from dutyloom.spec.refunds import RefundClaim
from tests.conftest import CliResult
from tests.desk_day import desk_now


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _open_claim(cli: Callable[..., CliResult], lodged: dict[str, str], amount: str = "5.00") -> str:
    """Pay in full, then correct the costs downward, so a real overpayment exists."""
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
        desk_now().isoformat(),
    )
    assert paid.code == 0, paid.text
    amended = cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "value corrected")
    assert amended.code == 0, amended.text
    assert cli("declaration", "set-costs", "--declaration", "DECL-1", "--freight", "10").code == 0
    assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
    assert cli("declaration", "assess", "--declaration", "DECL-1").code == 0
    result = cli(
        "payment",
        "refund-open",
        "--assessment",
        lodged["assessment_id"],
        "--amount",
        amount,
        "--reason",
        "overpaid",
    )
    assert result.code == 0, result.text
    return str(result.payload["claim"])


class TestRefundsCommand:
    def test_no_claims_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "refunds"))
        assert payload["open_count"] == 0
        assert payload["open_amount"] == "$0.00"
        assert payload["paid_amount"] == "$0.00"
        assert payload["oldest_open_days"] == 0
        assert payload["open_claims"] == []
        states = {row["state"]: row for row in payload["states"]}
        assert set(states) == {"open", "submitted", "approved", "rejected", "paid", "withdrawn"}

    def test_an_open_claim_counts_as_waiting(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _open_claim(cli, lodged)
        payload = _json(cli("report", "refunds"))
        row = payload["open_claims"][0]
        assert row["trader"] == "ACME"
        assert row["declaration"] == "DECL-1"
        assert row["amount"] == "$5.00"
        assert row["state"] == "open"
        assert payload["open_count"] == 1
        assert payload["open_amount"] == "$5.00"

    def test_a_paid_claim_leaves_the_waiting_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _open_claim(cli, lodged)
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert cli("payment", "refund-decide", "--claim", claim, "--approve").code == 0
        assert cli("payment", "refund-pay", "--claim", claim, "--reference", "REF-1").code == 0
        payload = _json(cli("report", "refunds"))
        assert payload["open_count"] == 0
        assert payload["paid_amount"] == "$5.00"
        states = {row["state"]: row for row in payload["states"]}
        assert states["paid"]["count"] == 1

    def test_a_rejected_claim_stays_counted(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _open_claim(cli, lodged)
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert (
            cli("payment", "refund-decide", "--claim", claim, "--reject", "--note", "not eligible").code == 0
        )
        payload = _json(cli("report", "refunds"))
        states = {row["state"]: row for row in payload["states"]}
        assert states["rejected"]["count"] == 1
        assert states["rejected"]["amount"] == "$5.00"
        assert payload["open_count"] == 0
        assert payload["paid_amount"] == "$0.00"

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "refunds", "--trader", "NOPE").code == 2


class TestRefundAges:
    def test_the_oldest_waiting_claim_sets_the_age(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _open_claim(cli, lodged)
        payload = _json(cli("report", "refunds"))
        assert payload["open_claims"][0]["claim"] == claim
        assert payload["oldest_open_days"] >= 0

    def test_the_states_are_listed_in_lifecycle_order(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "refunds"))
        states = [row["state"] for row in payload["states"]]
        assert states == ["open", "submitted", "approved", "rejected", "paid", "withdrawn"]


def _claim(reason: str, cents: int, state: RefundState = RefundState.OPEN) -> RefundClaim:
    return RefundClaim(
        id=f"RF-{reason}-{cents}",
        assessment_id="AS-1",
        trader_id="TR-1",
        amount=Money(cents),
        reason=reason,
        state=state,
        reference=None,
        opened_at=datetime(2026, 3, 2, tzinfo=UTC),
    )


class TestReasonsOf:
    def test_the_same_reason_written_twice_is_one_row(self) -> None:
        rows = refunds.reasons_of([_claim("Overpaid  twice", 100), _claim("overpaid twice", 200)])
        assert len(rows) == 1
        assert rows[0].count == 2
        assert rows[0].amount.cents == 300

    def test_the_first_spelling_is_the_one_shown(self) -> None:
        rows = refunds.reasons_of([_claim("Overpaid Twice", 100), _claim("overpaid twice", 100)])
        assert rows[0].reason == "Overpaid Twice"

    def test_paid_and_claimed_are_carried_separately(self) -> None:
        rows = refunds.reasons_of([_claim("duplicate", 100, RefundState.PAID), _claim("duplicate", 400)])
        assert rows[0].amount.cents == 500
        assert rows[0].paid.cents == 100

    def test_a_refusal_is_counted(self) -> None:
        rows = refunds.reasons_of([_claim("late", 100, RefundState.REJECTED)])
        assert rows[0].refused == 1

    def test_the_most_frequent_reason_leads(self) -> None:
        rows = refunds.reasons_of([_claim("a", 100), _claim("a", 100), _claim("b", 900)])
        assert rows[0].reason == "a"

    def test_nothing_claimed_folds_to_nothing(self) -> None:
        assert refunds.reasons_of([]) == ()


class TestByReason:
    def test_the_payload_carries_the_reasons_by_default(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _open_claim(cli, lodged)
        payload = _json(cli("report", "refunds"))
        assert payload["grouped_by"] == "state"
        reasons = payload["reasons"]
        assert isinstance(reasons, list)
        assert reasons[0]["reason"] == "overpaid"

    def test_the_flag_moves_the_rows_to_reasons(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _open_claim(cli, lodged)
        payload = _json(cli("report", "refunds", "--by-reason"))
        assert payload["grouped_by"] == "reason"
        assert payload["rows"][0]["reason"] == "overpaid"
        assert payload["rows"][0]["paid"] == "$0.00"

    def test_no_claims_has_no_reason_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "refunds", "--by-reason"))
        assert payload["rows"] == []


def _refused(note: str | None, cents: int) -> RefundClaim:
    return RefundClaim(
        id=f"RF-{note}-{cents}",
        assessment_id="AS-1",
        trader_id="TR-1",
        amount=Money(cents),
        reason="overpaid",
        state=RefundState.REJECTED,
        reference=None,
        opened_at=datetime(2026, 3, 2, tzinfo=UTC),
        decision_note=note,
    )


class TestRefusalsOf:
    def test_only_refused_claims_are_folded(self) -> None:
        rows = refunds.refusals_of([_refused("no overpayment", 100), _claim("x", 100)])
        assert rows[0].count == 1
        assert rows[0].refused == 1

    def test_the_same_note_written_twice_is_one_row(self) -> None:
        rows = refunds.refusals_of([_refused("No  Overpayment", 100), _refused("no overpayment", 200)])
        assert len(rows) == 1
        assert rows[0].amount.cents == 300

    def test_a_refusal_with_no_note_keeps_a_row(self) -> None:
        rows = refunds.refusals_of([_refused(None, 100)])
        assert rows[0].reason == "unstated"

    def test_nothing_paid_on_a_refusal(self) -> None:
        assert refunds.refusals_of([_refused("no", 100)])[0].paid.cents == 0

    def test_nothing_refused_folds_to_nothing(self) -> None:
        assert refunds.refusals_of([]) == ()


class TestByRefusal:
    def test_a_refused_claim_shows_under_its_note(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _open_claim(cli, lodged)
        refused = cli(
            "payment",
            "refund-decide",
            "--claim",
            claim,
            "--reject",
            "--note",
            "no overpayment",
        )
        assert refused.code == 0, refused.text
        payload = _json(cli("report", "refunds", "--by-refusal"))
        assert payload["grouped_by"] == "refusal"
        assert payload["rows"][0]["reason"] == "no overpayment"
        assert payload["rows"][0]["refused"] == 1

    def test_both_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "refunds", "--by-reason", "--by-refusal").code == 2

    def test_the_refusals_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "refunds"))
        assert isinstance(payload["refusals"], list)


def _trader_claim(trader: str, cents: int, state: RefundState = RefundState.OPEN) -> RefundClaim:
    return RefundClaim(
        id=f"RF-{trader}-{cents}-{state.value}",
        assessment_id="AS-1",
        trader_id=trader,
        amount=Money(cents),
        reason="overpaid",
        state=state,
        reference=None,
        opened_at=datetime(2026, 3, 2, tzinfo=UTC),
    )


class TestByTraderFold:
    def test_one_row_per_trader(self) -> None:
        rows = refunds.by_trader([_trader_claim("TR-1", 100), _trader_claim("TR-2", 200)])
        assert {row.trader for row in rows} == {"TR-1", "TR-2"}

    def test_open_claims_lead_the_list(self) -> None:
        rows = refunds.by_trader(
            [
                _trader_claim("TR-1", 900, RefundState.PAID),
                _trader_claim("TR-2", 100, RefundState.OPEN),
            ]
        )
        assert rows[0].trader == "TR-2"

    def test_the_money_is_carried_both_ways(self) -> None:
        rows = refunds.by_trader([_trader_claim("TR-1", 100, RefundState.PAID), _trader_claim("TR-1", 400)])
        assert rows[0].claimed.cents == 500
        assert rows[0].paid.cents == 100

    def test_a_refusal_is_counted(self) -> None:
        rows = refunds.by_trader([_trader_claim("TR-1", 100, RefundState.REJECTED)])
        assert rows[0].refused == 1
        assert rows[0].open_count == 0

    def test_nothing_claimed_folds_to_nothing(self) -> None:
        assert refunds.by_trader([]) == ()


class TestByTraderFlag:
    def test_the_flag_moves_the_rows_to_traders(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _open_claim(cli, lodged)
        payload = _json(cli("report", "refunds", "--by-trader"))
        assert payload["grouped_by"] == "trader"
        assert payload["rows"][0]["trader"] == "ACME"
        assert payload["rows"][0]["open_count"] == 1

    def test_three_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "refunds", "--by-reason", "--by-trader").code == 2

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "refunds"))
        assert isinstance(payload["traders"], list)
