"""``report punctuality``: who pays late, measured in days rather than in interest.

Interest says what the lateness cost; this report says who caused it. The distinction
matters because two traders can carry the same interest with very different habits, so the
tests pin the gap from raised to covered, the worst case beside the mean, and the trader
whose charge is still open being listed instead of dropped.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.reports import punctuality
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult], amount: str, reference: str = "PAY-1") -> None:
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        "2026-03-09T09:00:00+00:00",
        "--reference",
        reference,
    )
    assert paid.code == 0, paid.text


class TestDaysToCover:
    def test_an_open_charge_has_no_gap(self) -> None:
        assert punctuality.days_to_cover("2026-03-01T00:00:00Z", None) is None

    def test_the_gap_is_whole_days(self) -> None:
        assert punctuality.days_to_cover("2026-03-01T00:00:00Z", "2026-03-09T00:00:00Z") == 8

    def test_a_payment_before_the_charge_is_clamped(self) -> None:
        assert punctuality.days_to_cover("2026-03-09T00:00:00Z", "2026-03-01T00:00:00Z") == 0


class _Row(dict):
    """A settlement row as the repo hands it over."""


def _row(trader: str, raised: str, covered: str | None, total: int = 1000, allocated: int = 1000) -> Any:
    return _Row(
        trader_id=trader,
        raised_at=raised,
        covered_at=covered,
        total_cents=total,
        allocated_cents=allocated,
    )


class TestFold:
    def test_the_mean_is_over_settled_charges(self) -> None:
        rows = [
            _row("TR-1", "2026-03-01T00:00:00Z", "2026-03-03T00:00:00Z"),
            _row("TR-1", "2026-03-01T00:00:00Z", "2026-03-07T00:00:00Z"),
        ]
        line = punctuality.fold(rows, {"TR-1": "ACME"})[0]
        assert line.mean_days == 4
        assert line.worst_days == 6
        assert line.settled == 2

    def test_an_open_charge_is_counted_and_priced(self) -> None:
        rows = [_row("TR-1", "2026-03-01T00:00:00Z", None, total=5_000, allocated=2_000)]
        line = punctuality.fold(rows, {"TR-1": "ACME"})[0]
        assert line.raised == 1
        assert line.settled == 0
        assert line.still_open == 1
        assert line.open_amount.cents == 3_000

    def test_a_trader_with_no_settled_charge_still_appears(self) -> None:
        rows = [_row("TR-1", "2026-03-01T00:00:00Z", None)]
        assert punctuality.fold(rows, {"TR-1": "ACME"})[0].mean_days == 0

    def test_the_slowest_trader_leads(self) -> None:
        rows = [
            _row("TR-1", "2026-03-01T00:00:00Z", "2026-03-02T00:00:00Z"),
            _row("TR-2", "2026-03-01T00:00:00Z", "2026-03-20T00:00:00Z"),
        ]
        lines = punctuality.fold(rows, {"TR-1": "FAST", "TR-2": "SLOW"})
        assert [line.trader for line in lines] == ["SLOW", "FAST"]

    def test_nothing_raised_folds_to_nothing(self) -> None:
        assert punctuality.fold([], {}) == ()


class TestCommand:
    def test_nothing_raised_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "punctuality", "--until", "2000-01-01T00:00:00Z"))
        assert payload["rows"] == []
        assert payload["mean_days"] == 0

    def test_an_unpaid_charge_lists_the_trader(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "punctuality"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["raised"] == 1
        assert row["settled"] == 0
        assert row["still_open"] == 1
        assert row["open_amount"].startswith("$")

    def test_a_paid_charge_reports_the_gap(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        total = str(_json(cli("report", "aging"))["rows"][0]["balance"]).replace("$", "").replace(",", "")
        _pay(cli, total)
        payload = _json(cli("report", "punctuality"))
        row = payload["rows"][0]
        assert row["settled"] == 1
        assert row["mean_days"] >= 0
        assert row["open_amount"] == "$0.00"

    def test_the_window_is_echoed_back(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(
            cli(
                "report",
                "punctuality",
                "--since",
                "2026-01-01T00:00:00Z",
                "--until",
                "2026-12-31T00:00:00Z",
            )
        )
        assert payload["since"] == "2026-01-01T00:00:00Z"
        assert payload["until"] == "2026-12-31T00:00:00Z"
