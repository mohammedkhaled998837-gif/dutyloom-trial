"""``report scorecard``: one trader's whole picture on one page.

The individual reports answer one question across the book, which is the wrong shape for
somebody deciding whether to renew a limit for a single trader. The tests pin that the
scorecard agrees with the reports it summarises, that a trader with no activity is left out
rather than listed as a row of zeroes, and that the collection ratio is stated in basis
points only where there is duty to collect.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.money import Money
from dutyloom.reports import scorecard
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _card(**overrides: Any) -> scorecard.Scorecard:
    base: dict[str, Any] = {
        "trader": "ACME",
        "name": "Acme Imports Ltd",
        "status": "active",
        "lodged": 1,
        "voided": 0,
        "held": 0,
        "duty_declared": Money(1_000_00),
        "outstanding": Money(250_00),
        "written_off": Money.zero(),
        "open_disputes": 0,
        "mean_days_to_pay": 0,
        "worst_days_to_pay": 0,
        "last_lodged_at": None,
    }
    base.update(overrides)
    return scorecard.Scorecard(**base)


class TestCollectionRatio:
    def test_a_half_paid_charge_is_five_thousand_basis_points(self) -> None:
        assert _card().collection_ratio_bp == 7_500

    def test_nothing_outstanding_is_everything_collected(self) -> None:
        assert _card(outstanding=Money.zero()).collection_ratio_bp == 10_000

    def test_no_duty_has_no_ratio(self) -> None:
        assert _card(duty_declared=Money.zero(), outstanding=Money.zero()).collection_ratio_bp == 0

    def test_more_outstanding_than_declared_never_goes_negative(self) -> None:
        assert _card(outstanding=Money(2_000_00)).collection_ratio_bp == 0


class TestCommand:
    def test_a_trader_with_a_lodged_declaration_appears(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "scorecard"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["name"] == "Acme Imports Ltd"
        assert row["lodged"] >= 1

    def test_the_outstanding_matches_the_statement(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "scorecard"))
        statements = _json(cli("report", "statements"))
        assert payload["outstanding"] == statements["rows"][0]["closing_balance"]

    def test_an_untouched_trader_is_left_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("trader", "add", "--code", "BETA", "--name", "Beta Trading")
        payload = _json(cli("report", "scorecard"))
        assert [row["trader"] for row in payload["rows"]] == []

    def test_one_trader_can_be_asked_for(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "scorecard", "--trader", "ACME"))
        assert len(payload["rows"]) == 1

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "scorecard", "--trader", "NOPE").code == 2

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "scorecard", "--limit", "0").code == 2

    def test_a_write_off_shows_against_the_trader(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        written = cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--reason",
            "customer gone",
        )
        assert written.code == 0, written.text
        payload = _json(cli("report", "scorecard"))
        row = payload["rows"][0]
        assert row["written_off"] == "$100.00"
        assert row["outstanding"] != row["duty_declared"]
