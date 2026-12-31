"""Drawback claims by state, and the window that closes on them."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.rates import Rate
from dutyloom.reports import drawback
from dutyloom.spec.drawback import DrawbackClaim
from dutyloom.spec.enums import DrawbackState
from tests.conftest import CliResult
from tests.desk_day import desk_now

NOW = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _claim(
    cli: Callable[..., CliResult], lodged: dict[str, str], *, rate: str = "50%", window: int = 90
) -> str:
    """Pay the duty, set the drawback terms, and open one claim."""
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
    assert cli("config", "set-drawback", "--rate", rate, "--window-days", str(window)).code == 0
    opened = cli(
        "drawback",
        "open",
        "--assessment",
        lodged["assessment_id"],
        "--export-reference",
        "EXP-1",
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["claim"])


class TestDrawbackCommand:
    def test_no_claims_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "drawback"))
        assert payload["open_count"] == 0
        assert payload["paid_amount"] == "$0.00"
        assert payload["at_risk"] == "$0.00"
        assert payload["claims"] == []
        states = [row["state"] for row in payload["states"]]
        assert states == ["draft", "submitted", "approved", "rejected", "paid", "withdrawn"]

    def test_a_draft_claim_is_waiting_with_its_window(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        payload = _json(cli("report", "drawback"))
        row = payload["claims"][0]
        assert row["claim"] == claim
        assert row["trader"] == "ACME"
        assert row["declaration"] == "DECL-1"
        assert row["state"] == "draft"
        assert row["days_left"] == 90
        assert row["late"] is False
        assert payload["open_count"] == 1

    def test_a_short_window_is_at_risk(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _claim(cli, lodged, window=7)
        payload = _json(cli("report", "drawback"))
        assert payload["at_risk"] == payload["claims"][0]["claim_amount"]

    def test_a_paid_claim_leaves_the_working_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert cli("drawback", "approve", "--claim", claim).code == 0
        assert cli("drawback", "pay", "--claim", claim).code == 0
        payload = _json(cli("report", "drawback"))
        assert payload["claims"] == []
        assert payload["open_count"] == 0
        states = {row["state"]: row for row in payload["states"]}
        assert states["paid"]["count"] == 1
        assert payload["paid_amount"] == states["paid"]["claim_amount"]

    def test_a_rejected_claim_stays_counted(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert cli("drawback", "reject", "--claim", claim).code == 0
        payload = _json(cli("report", "drawback"))
        states = {row["state"]: row for row in payload["states"]}
        assert states["rejected"]["count"] == 1
        assert payload["paid_amount"] == "$0.00"
        assert payload["claims"] == []

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "drawback", "--trader", "NOPE").code == 2

    def test_the_state_filter_keeps_one_state(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert cli("drawback", "approve", "--claim", claim).code == 0
        approved = _json(cli("report", "drawback", "--state", "approved"))
        assert approved["open_count"] == 1
        assert approved["claims"][0]["state"] == "approved"
        paid = _json(cli("report", "drawback", "--state", "paid"))
        assert paid["claims"] == []

    def test_an_unknown_state_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "drawback", "--state", "nonsense").code == 2


def _record(
    trader_id: str,
    state: DrawbackState,
    cents: int = 1_000,
    window_end: datetime | None = None,
) -> DrawbackClaim:
    return DrawbackClaim(
        id=f"DBK-{trader_id}-{state.value}-{cents}",
        trader_id=trader_id,
        declaration_id="DECL-1",
        assessment_id="ASM-1",
        duty_paid=Money(cents),
        claim_rate=Rate.parse("100%"),
        claim_amount=Money(cents),
        window_end=window_end or datetime(2026, 3, 20, tzinfo=UTC),
        state=state,
        export_reference=None,
        decided_at=None,
        created_at=datetime(2026, 3, 2, tzinfo=UTC),
        updated_at=datetime(2026, 3, 2, tzinfo=UTC),
    )


class TestByTraderFold:
    def test_one_row_per_trader(self) -> None:
        rows = drawback.by_trader_of(
            [_record("TR-1", DrawbackState.DRAFT), _record("TR-2", DrawbackState.PAID)], NOW
        )
        assert {row.trader for row in rows} == {"TR-1", "TR-2"}

    def test_open_and_settled_are_counted_apart(self) -> None:
        rows = drawback.by_trader_of(
            [_record("TR-1", DrawbackState.DRAFT), _record("TR-1", DrawbackState.PAID)], NOW
        )
        assert rows[0].count == 2
        assert rows[0].open_count == 1
        assert rows[0].paid.cents == 1_000

    def test_a_claim_closing_soon_is_at_risk(self) -> None:
        soon = datetime(2026, 3, 5, tzinfo=UTC)
        rows = drawback.by_trader_of([_record("TR-1", DrawbackState.DRAFT, window_end=soon)], NOW)
        assert rows[0].at_risk.cents == 1_000

    def test_a_claim_with_a_long_window_is_not_at_risk(self) -> None:
        far = datetime(2026, 6, 1, tzinfo=UTC)
        rows = drawback.by_trader_of([_record("TR-1", DrawbackState.DRAFT, window_end=far)], NOW)
        assert rows[0].at_risk.cents == 0
        assert rows[0].soonest_days == 91

    def test_a_settled_trader_has_no_soonest_day(self) -> None:
        rows = drawback.by_trader_of([_record("TR-1", DrawbackState.PAID)], NOW)
        assert rows[0].soonest_days is None

    def test_the_trader_with_most_at_risk_leads(self) -> None:
        rows = drawback.by_trader_of(
            [
                _record("TR-1", DrawbackState.DRAFT, 100, datetime(2026, 3, 5, tzinfo=UTC)),
                _record("TR-2", DrawbackState.DRAFT, 900, datetime(2026, 3, 6, tzinfo=UTC)),
            ],
            NOW,
        )
        assert rows[0].trader == "TR-2"


class TestByTraderFlag:
    def test_the_flag_moves_the_rows_to_traders(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged)
        payload = _json(cli("report", "drawback", "--by-trader"))
        assert payload["grouped_by"] == "trader"
        assert payload["rows"][0]["trader"] == "ACME"

    def test_the_default_lists_each_claim(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged)
        payload = _json(cli("report", "drawback"))
        assert payload["grouped_by"] == "claim"
        assert isinstance(payload["claims"], list)

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged)
        payload = _json(cli("report", "drawback"))
        assert isinstance(payload["traders"], list)


class TestClosingOnly:
    def test_a_claim_inside_the_window_is_kept(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged, window=5)
        payload = _json(cli("report", "drawback", "--closing-only"))
        assert payload["claims"]

    def test_a_claim_with_a_long_window_is_dropped(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged, window=200)
        payload = _json(cli("report", "drawback", "--closing-only"))
        assert payload["claims"] == []

    def test_the_states_are_still_counted(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged, window=200)
        payload = _json(cli("report", "drawback", "--closing-only"))
        assert sum(bucket["count"] for bucket in payload["states"]) == 1


def _line(days_left: int, cents: int = 10_000, claim: str = "DBC-1") -> drawback.DrawbackLine:
    return drawback.DrawbackLine(
        claim=claim,
        trader="ACME",
        declaration="DECL-1",
        claim_amount=Money(cents),
        state=DrawbackState.DRAFT.value,
        days_left=days_left,
    )


class TestClosingSummary:
    def test_nothing_inside_the_window_has_no_soonest_day(self) -> None:
        report = drawback.DrawbackReport(buckets=(), lines=(_line(60),), as_of=NOW)
        closing = report.closing
        assert closing.count == 0
        assert closing.soonest_days is None
        assert closing.amount.cents == 0

    def test_the_window_counts_every_claim_inside_it(self) -> None:
        report = drawback.DrawbackReport(
            buckets=(),
            lines=(_line(3, claim="DBC-1"), _line(9, claim="DBC-2"), _line(40, claim="DBC-3")),
            as_of=NOW,
        )
        closing = report.closing
        assert closing.count == 2
        assert closing.amount.cents == 20_000
        assert closing.soonest_days == 3

    def test_a_late_claim_stays_in_the_headline(self) -> None:
        report = drawback.DrawbackReport(buckets=(), lines=(_line(-4),), as_of=NOW)
        closing = report.closing
        assert closing.count == 1
        assert closing.late_count == 1
        assert closing.soonest_days == -4

    def test_the_at_risk_money_is_the_window_amount(self) -> None:
        report = drawback.DrawbackReport(buckets=(), lines=(_line(2, cents=5_000), _line(80)), as_of=NOW)
        assert report.at_risk.cents == report.closing.amount.cents == 5_000

    def test_a_wider_window_takes_more_claims(self) -> None:
        report = drawback.DrawbackReport(buckets=(), lines=(_line(30),), as_of=NOW, closing_days=45)
        assert report.closing.count == 1
        assert report.closing.days == 45

    def test_the_summary_carries_the_days_and_money_as_text(self) -> None:
        report = drawback.DrawbackReport(buckets=(), lines=(_line(1, cents=12_500),), as_of=NOW)
        payload = report.to_dict()["closing"]
        assert payload == {
            "days": drawback.CLOSING_DAYS,
            "count": 1,
            "late_count": 0,
            "amount": "$125.00",
            "soonest_days": 1,
        }


class TestClosingDaysOption:
    def test_the_default_window_is_the_module_one(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "drawback"))
        assert payload["closing"]["days"] == drawback.CLOSING_DAYS
        assert payload["closing"]["count"] == 0

    def test_a_narrow_window_leaves_the_claim_out_of_both_views(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged, window=5)
        payload = _json(cli("report", "drawback", "--closing-only", "--closing-days", "3"))
        assert payload["claims"] == []
        assert payload["closing"]["count"] == 0
        assert payload["closing"]["soonest_days"] is None

    def test_a_wider_window_takes_a_longer_claim(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged, window=200)
        payload = _json(cli("report", "drawback", "--closing-only", "--closing-days", "365"))
        assert len(payload["claims"]) == 1
        assert payload["closing"]["count"] == 1

    def test_a_zero_window_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "drawback", "--closing-days", "0")
        assert result.code == 2
        assert not result.has_payload

    def test_the_headline_follows_a_state_filter(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged, window=4)
        kept = _json(cli("report", "drawback", "--closing-only", "--state", "draft"))
        assert kept["closing"]["count"] == 1
        other = _json(cli("report", "drawback", "--closing-only", "--state", "approved"))
        assert other["claims"] == []
        assert other["closing"]["count"] == 0

    def test_the_trader_rows_keep_their_own_window(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged, window=6)
        payload = _json(cli("report", "drawback", "--by-trader", "--closing-days", "10"))
        assert payload["closing"]["days"] == 10
        assert payload["rows"][0]["soonest_days"] == 6

    def test_the_window_is_the_same_number_in_both_views(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged, window=12)
        payload = _json(cli("report", "drawback", "--closing-only"))
        assert payload["closing"]["count"] == len(payload["claims"]) == 1
        assert payload["closing"]["amount"] == payload["at_risk"]
