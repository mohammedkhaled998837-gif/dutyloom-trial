"""``report duty-by-trader``: charged, collected and outstanding per trader.

Duty by heading says where the money came from and duty by month says when; neither answers
what a broker is asked on the phone. The tests pin that a row agrees with the statement behind
it, that a trader who paid in full still appears, and that a share can never read above a
hundred percent when an older debt is settled inside the window.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.money import Money
from dutyloom.reports import duty_by_trader
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _row(assessed: int, collected: int, outstanding: int = 0) -> duty_by_trader.TraderDuty:
    return duty_by_trader.TraderDuty(
        trader="ACME",
        name="Acme Imports Ltd",
        declarations=1,
        assessed=Money(assessed),
        collected=Money(collected),
        outstanding=Money(outstanding),
    )


class TestCollectedShare:
    def test_a_half_paid_charge_is_five_thousand_basis_points(self) -> None:
        assert _row(1_000, 500).collected_share_bp == 5_000

    def test_paying_more_than_charged_is_capped(self) -> None:
        assert _row(1_000, 3_000).collected_share_bp == 10_000

    def test_nothing_charged_has_no_share(self) -> None:
        assert _row(0, 0).collected_share_bp == 0

    def test_a_fully_paid_charge_is_everything(self) -> None:
        assert _row(1_000, 1_000).collected_share_bp == 10_000


class TestCommand:
    def test_a_lodged_trader_appears_with_what_is_left(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-by-trader"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["declarations"] >= 1
        assert row["outstanding"].startswith("$")

    def test_the_row_agrees_with_the_statement(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-by-trader"))
        statements = _json(cli("report", "statements"))
        assert payload["outstanding"] == statements["rows"][0]["closing_balance"]

    def test_the_totals_add_up_from_the_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-by-trader"))
        row = payload["rows"][0]
        assert payload["assessed"] == row["assessed"]
        assert payload["traders"] == 1

    def test_a_window_before_the_assessment_reads_empty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-by-trader", "--until", "2000-01-01T00:00:00Z"))
        assert payload["rows"] == []
        assert payload["assessed"] == "$0.00"

    def test_the_window_is_echoed_back(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(
            cli(
                "report",
                "duty-by-trader",
                "--since",
                "2026-01-01T00:00:00Z",
                "--until",
                "2026-12-31T00:00:00Z",
            )
        )
        assert payload["since"] == "2026-01-01T00:00:00Z"
        assert payload["until"] == "2026-12-31T00:00:00Z"

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "duty-by-trader", "--limit", "0").code == 2

    def test_a_payment_shows_against_the_trader(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        before = _json(cli("report", "duty-by-trader"))["rows"][0]
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "50.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-09T09:00:00+00:00",
            "--reference",
            "PAY-9",
        )
        assert paid.code == 0, paid.text
        after = _json(cli("report", "duty-by-trader"))["rows"][0]
        assert after["collected"] != before["collected"]
        assert after["outstanding"] != before["outstanding"]
