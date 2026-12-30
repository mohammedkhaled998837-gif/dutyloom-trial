"""A trader's statement for a period.

The opening is not stored: it is the closing balance less the period's charges plus the
period's payments, so a statement always adds up to the balance beside it.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _period(days: int = 1) -> tuple[str, str]:
    now = datetime.now(tz=UTC)
    return (now - timedelta(days=days)).isoformat(), (now + timedelta(days=1)).isoformat()


def _pay(cli: Callable[..., CliResult], amount: str) -> None:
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
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text


def _statement(cli: Callable[..., CliResult], days: int = 1) -> dict[str, Any]:
    start, end = _period(days)
    return _json(cli("trader", "statement", "ACME", "--from", start, "--to", end))


class TestStatement:
    def test_a_quiet_trader_has_an_empty_statement(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _statement(cli)
        assert payload["trader"] == "ACME"
        assert payload["charges"] == "$0.00"
        assert payload["payments"] == "$0.00"
        assert payload["rows"] == []

    def test_an_assessment_shows_as_a_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _statement(cli)
        assert payload["charges"] == "$889.83"
        assert [row["kind"] for row in payload["rows"]] == ["charge"]
        assert payload["rows"][0]["reference"] == "DECL-1"

    def test_a_payment_shows_as_a_credit(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _pay(cli, "100.00")
        payload = _statement(cli)
        assert payload["payments"] == "$100.00"
        assert [row["debit"] for row in payload["rows"]] == [True, False]

    def test_the_statement_adds_up(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _pay(cli, "100.00")
        payload = _statement(cli)
        opening = int(str(payload["opening"]).replace("$", "").replace(".", ""))
        charges = int(str(payload["charges"]).replace("$", "").replace(".", ""))
        payments = int(str(payload["payments"]).replace("$", "").replace(".", ""))
        closing = int(str(payload["closing"]).replace("$", "").replace(".", ""))
        assert opening + charges - payments == closing

    def test_the_closing_is_what_the_balance_says(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "300.00")
        payload = _statement(cli)
        assert payload["closing"] == _json(cli("trader", "balance", "ACME"))["outstanding"]

    def test_a_period_that_ends_before_it_starts_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        now = datetime.now(tz=UTC)
        assert (
            cli(
                "trader",
                "statement",
                "ACME",
                "--from",
                (now + timedelta(days=1)).isoformat(),
                "--to",
                (now - timedelta(days=1)).isoformat(),
            ).code
            != 0
        )

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        start, end = _period()
        assert cli("trader", "statement", "NOPE", "--from", start, "--to", end).code != 0


class TestTheOpeningComesFromTheMovementsBeforeIt:
    """Defect 12: the opening was worked back from the balance beside the page.

    That balance is what is still owed on assessments, and it stops at zero: a trader who had
    paid more than they were charged read a statement whose opening carried the credit the wrong
    way round and whose closing said they had settled. The opening is now what the movements
    before the period leave owed, so an overpayment closes the page negative and stays visible.
    """

    def _window(self, cli: Callable[..., CliResult], start: str, end: str) -> dict[str, Any]:
        return _json(cli("trader", "statement", "ACME", "--from", start, "--to", end))

    def test_a_period_that_holds_every_movement_opens_at_nothing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "300.00")
        payload = self._window(cli, "2020-01-01T00:00:00+00:00", "2100-01-01T00:00:00+00:00")
        assert payload["opening"] == "$0.00"
        assert payload["charges"] != "$0.00"

    def test_an_overpayment_closes_the_page_negative(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "2000.00")
        payload = self._window(cli, "2020-01-01T00:00:00+00:00", "2100-01-01T00:00:00+00:00")
        assert str(payload["closing"]).startswith("-$"), payload["closing"]
        assert payload["closing"] == _json(cli("trader", "balance", "ACME"))["net"]

    def test_a_charge_before_the_window_is_the_opening_not_a_row(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = self._window(cli, "2100-01-01T00:00:00+00:00", "2100-12-31T00:00:00+00:00")
        assert payload["charges"] == "$0.00"
        assert payload["rows"] == []
        assert payload["opening"] == _json(cli("trader", "duty", "ACME"))["outstanding_total"]
        assert payload["closing"] == payload["opening"]

    def test_the_page_adds_up_from_the_opening(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "300.00")
        payload = self._window(cli, "2020-01-01T00:00:00+00:00", "2100-01-01T00:00:00+00:00")

        def cents(text: object) -> int:
            cleaned = str(text).replace("$", "").replace(",", "").replace("-", "")
            sign = -1 if str(text).startswith("-") else 1
            return sign * round(float(cleaned) * 100)

        assert cents(payload["opening"]) + cents(payload["charges"]) - cents(payload["payments"]) == cents(
            payload["closing"]
        )
