"""A statement with a window, and the balance it has to agree with.

A statement that started at zero mid-year would show a balance nobody could
reconcile, so everything before the window becomes the opening balance. And the
closing balance has to agree with the two reports that read the same ledger: what
aging says is owed, less the credit the account is holding.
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


def _pay(cli: Callable[..., CliResult], amount: str, reference: str, when: datetime) -> None:
    assert (
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            amount,
            "--method",
            "transfer",
            "--received-at",
            when.isoformat(),
            "--reference",
            reference,
        ).code
        == 0
    )


def _money(text: str) -> int:
    """Cents, from a formatted money string."""
    cleaned = text.replace("$", "").replace(",", "")
    return round(float(cleaned) * 100)


class TestTheWindow:
    def test_a_window_opens_with_what_came_before_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        now = datetime.now(tz=UTC)
        _pay(cli, "100.00", "BANK-1", now - timedelta(days=30))

        full = _json(cli("report", "statement", "--trader", "ACME"))
        windowed = _json(
            cli("report", "statement", "--trader", "ACME", "--since", (now - timedelta(days=1)).isoformat())
        )
        # The receipt is behind the window, so it opens the statement as a credit;
        # the charge, made today, is the only line inside it.
        assert _money(str(windowed["opening_balance"])) == -10_000
        assert [row["kind"] for row in windowed["rows"]] == ["charge"]
        assert _money(str(windowed["closing_balance"])) == _money(str(full["closing_balance"]))

    def test_a_window_that_starts_after_everything_opens_at_the_closing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        now = datetime.now(tz=UTC)
        _pay(cli, "100.00", "BANK-2", now - timedelta(days=10))
        later = _json(
            cli("report", "statement", "--trader", "ACME", "--since", (now + timedelta(days=1)).isoformat())
        )
        assert later["rows"] == []
        assert _money(str(later["opening_balance"])) == _money(str(later["closing_balance"]))

    def test_an_until_keeps_the_later_movement_out(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        now = datetime.now(tz=UTC)
        _pay(cli, "100.00", "BANK-3", now)
        earlier = _json(
            cli("report", "statement", "--trader", "ACME", "--until", (now - timedelta(days=1)).isoformat())
        )
        # Nothing had happened yet a day ago: no charge, no receipt, no balance.
        assert earlier["rows"] == []
        assert _money(str(earlier["closing_balance"])) == 0


class TestTheBalanceAgrees:
    def test_closing_balance_is_what_is_owed_less_the_credit_held(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        now = datetime.now(tz=UTC)
        _pay(cli, "500.00", "BANK-4", now)

        statement = _json(cli("report", "statement", "--trader", "ACME"))
        owed = _json(cli("report", "aging"))
        payments = cli("payment", "list", "--trader", "ACME").rows()
        credit = sum(_money(str(row["unallocated"])) for row in payments)

        expected = _money(str(owed["total_outstanding"])) - credit
        assert _money(str(statement["closing_balance"])) == expected
