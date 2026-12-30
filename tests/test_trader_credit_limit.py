"""A trader's credit ceiling: the duty they may owe at once.

The ceiling is a commercial fact agreed with the trader. It is one number in one
place: the file that shows exposure and the guard that refuses a lodgement read it
from the same column.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _limit(cli: Callable[..., CliResult], amount: str = "1000.00", code: str = "ACME") -> CliResult:
    return cli("trader", "credit-limit", code, "--limit", amount, "--reason", "agreed with the broker")


def _pay(cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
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
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text


class TestSetLimit:
    def test_a_ceiling_is_recorded(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(_limit(cli))
        assert payload["credit_limit"] == "$1,000.00"
        assert payload["exposure"] == "$0.00"
        assert payload["headroom"] == "$1,000.00"

    def test_the_ceiling_shows_on_the_trader(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _limit(cli).code == 0
        shown = _json(cli("trader", "show", "ACME"))
        row = shown["rows"][0]
        assert row["credit_limit"] == "$1,000.00"
        assert row["credit"]["headroom"] == "$1,000.00"

    def test_a_ceiling_can_be_raised(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _limit(cli).code == 0
        assert _json(_limit(cli, "5000.00"))["credit_limit"] == "$5,000.00"

    def test_a_ceiling_can_be_cleared(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _limit(cli).code == 0
        cleared = _json(cli("trader", "credit-limit", "ACME", "--clear"))
        assert cleared["credit_limit"] is None
        assert cleared["headroom"] is None

    def test_the_exposure_counts_the_duty_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(_limit(cli, "100000.00"))
        assert payload["exposure"] == lodged["total"]
        assert payload["over_limit"] is False

    def test_the_change_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _limit(cli).code == 0
        payload = _json(cli("audit", "list", "--entity", "trader"))
        assert any(row["action"] == "credit_limit" for row in payload["rows"])


class TestRefusals:
    def test_a_zero_ceiling_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _limit(cli, "0").code != 0

    def test_a_negative_ceiling_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _limit(cli, "-5").code != 0

    def test_a_ceiling_below_the_duty_owed_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _limit(cli, "1.00").code != 0
        assert _json(cli("trader", "show", "ACME"))["rows"][0]["credit_limit"] is None

    def test_both_a_limit_and_a_clear_are_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "credit-limit", "ACME", "--limit", "10", "--clear").code != 0

    def test_neither_a_limit_nor_a_clear_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "credit-limit", "ACME").code != 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _limit(cli, code="NOPE").code != 0


def _declare(cli: Callable[..., CliResult], number: str) -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "10",
        "--unit-price",
        "900",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


class TestTheCeilingGuardsLodging:
    def test_a_ceiling_with_room_does_not_block_the_lodge(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _limit(cli, "100000.00").code == 0
        _declare(cli, "DECL-1")
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0

    def test_a_lodgement_is_refused_once_the_trader_is_over_the_ceiling(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _limit(cli, "500.00").code == 0
        _declare(cli, "DECL-1")
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
        _declare(cli, "DECL-2")
        refused = cli("declaration", "lodge", "--declaration", "DECL-2")
        assert refused.code != 0
        assert _json(cli("trader", "show", "ACME"))["rows"][0]["credit"]["over_limit"] is True

    def test_paying_the_duty_lets_the_trader_lodge_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _limit(cli, "1000.00").code == 0
        _pay(cli, lodged)
        _declare(cli, "DECL-2")
        assert cli("declaration", "lodge", "--declaration", "DECL-2").code == 0

    def test_a_trader_without_a_ceiling_is_never_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1")
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
        _declare(cli, "DECL-2")
        assert cli("declaration", "lodge", "--declaration", "DECL-2").code == 0
