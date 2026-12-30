"""Money received in a month, split by how it arrived."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.reports import methods
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult], amount: str, method: str, at: str) -> str:
    result = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        method,
        "--received-at",
        at,
    )
    assert result.code == 0, result.text
    return str(result.payload["payment"]["id"])


def _month() -> str:
    return datetime.now(tz=UTC).strftime("%Y-%m")


class TestCollectionsCommand:
    def test_a_month_with_no_money_reads_empty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "collections", "--month", _month()))
        assert payload["count"] == 0
        assert payload["received"] == "$0.00"
        assert payload["net"] == "$0.00"
        assert payload["methods"] == []
        assert payload["month"] == _month()

    def test_each_method_is_its_own_row(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        now = datetime.now(tz=UTC).isoformat()
        _pay(cli, "100", "transfer", now)
        _pay(cli, "40", "cash", now)
        _pay(cli, "10", "cash", now)
        payload = _json(cli("report", "collections", "--month", _month()))
        rows = {row["method"]: row for row in payload["methods"]}
        assert set(rows) == {"transfer", "cash"}
        assert rows["transfer"]["received"] == "$100.00"
        assert rows["cash"]["count"] == 2
        assert rows["cash"]["received"] == "$50.00"
        assert payload["count"] == 3
        assert payload["received"] == "$150.00"
        assert payload["net"] == "$150.00"

    def test_the_biggest_net_comes_first(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        now = datetime.now(tz=UTC).isoformat()
        _pay(cli, "20", "cash", now)
        _pay(cli, "200", "transfer", now)
        rows = _json(cli("report", "collections", "--month", _month()))["methods"]
        assert [row["method"] for row in rows] == ["transfer", "cash"]

    def test_a_reversal_is_taken_out_of_the_net(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        now = datetime.now(tz=UTC).isoformat()
        payment = _pay(cli, "100", "cheque", now)
        assert cli("payment", "reverse", "--payment", payment, "--reason", "bounced").code == 0
        payload = _json(cli("report", "collections", "--month", _month()))
        row = payload["methods"][0]
        assert row["method"] == "cheque"
        assert row["received"] == "$100.00"
        assert row["reversed"] == "$100.00"
        assert row["net"] == "$0.00"
        assert payload["net"] == "$0.00"
        assert payload["reversed"] == "$100.00"

    def test_money_from_another_month_is_not_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "100", "transfer", "2020-01-15T10:00:00+00:00")
        payload = _json(cli("report", "collections", "--month", _month()))
        assert payload["count"] == 0

    def test_a_bad_month_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "collections", "--month", "2026-13").code == 2

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "collections", "--month", _month(), "--trader", "NOPE").code == 2


class TestByTrader:
    def test_the_flag_shows_who_paid(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _pay(cli, "50.00", "transfer", datetime.now(tz=UTC).isoformat())
        payload = _json(cli("report", "collections", "--month", _month(), "--by-trader"))
        assert payload["grouped_by"] == "trader"
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["received"] == "$50.00"
        assert row["methods"] == ["transfer"]

    def test_the_default_stays_one_row_per_method(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "50.00", "transfer", datetime.now(tz=UTC).isoformat())
        payload = _json(cli("report", "collections", "--month", _month()))
        assert payload["grouped_by"] == "method"
        assert payload["methods"][0]["method"] == "transfer"

    def test_a_reversal_stays_in_the_trader_row(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "50.00", "cheque", datetime.now(tz=UTC).isoformat())
        reversed_ok = cli(
            "payment",
            "reverse",
            "--payment",
            payment_id,
            "--reason",
            "cheque bounced",
        )
        assert reversed_ok.code == 0, reversed_ok.text
        payload = _json(cli("report", "collections", "--month", _month(), "--by-trader"))
        row = payload["rows"][0]
        assert row["received"] == "$50.00"
        assert row["reversed"] == "$50.00"
        assert row["net"] == "$0.00"

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "collections", "--month", _month()))
        assert isinstance(payload["traders"], list)


class TestReversalRate:
    def test_a_half_reversed_method_is_five_thousand_basis_points(self) -> None:
        bucket = methods.MethodBucket(
            method="cheque", count=1, received=Money(1_000), reversed_amount=Money(500)
        )
        assert bucket.reversal_rate_bp == 5_000

    def test_a_clean_method_has_no_rate(self) -> None:
        bucket = methods.MethodBucket(
            method="transfer", count=1, received=Money(1_000), reversed_amount=Money.zero()
        )
        assert bucket.reversal_rate_bp == 0

    def test_nothing_received_has_no_rate(self) -> None:
        bucket = methods.MethodBucket(
            method="cash", count=0, received=Money.zero(), reversed_amount=Money.zero()
        )
        assert bucket.reversal_rate_bp == 0


class TestReversedOnly:
    def test_the_flag_keeps_the_methods_that_lost_money(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        kept = _pay(cli, "50.00", "cheque", datetime.now(tz=UTC).isoformat())
        _pay(cli, "20.00", "transfer", datetime.now(tz=UTC).isoformat())
        assert cli("payment", "reverse", "--payment", kept, "--reason", "bounced").code == 0
        payload = _json(cli("report", "collections", "--month", _month(), "--reversed-only"))
        assert [row["method"] for row in payload["methods"]] == ["cheque"]

    def test_the_flag_keeps_the_traders_that_lost_money(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        kept = _pay(cli, "50.00", "cheque", datetime.now(tz=UTC).isoformat())
        assert cli("payment", "reverse", "--payment", kept, "--reason", "bounced").code == 0
        payload = _json(cli("report", "collections", "--month", _month(), "--by-trader", "--reversed-only"))
        assert payload["rows"][0]["reversal_rate_bp"] == 10_000

    def test_a_clean_month_reads_empty_under_the_flag(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "20.00", "transfer", datetime.now(tz=UTC).isoformat())
        payload = _json(cli("report", "collections", "--month", _month(), "--reversed-only"))
        assert payload["methods"] == []
