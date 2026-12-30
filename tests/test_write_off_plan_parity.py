"""The write-off plan is the write-off, undone.

The dry run used to answer one question - does the amount fit - and then promise the write-off
would happen. The write itself refuses a voided declaration, a disputed charge, a held
declaration and an amount above the limit with no second approval. The plan now runs the write
inside a savepoint, so it refuses exactly what the write refuses.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _plan(cli: Callable[..., CliResult], amount: str, *extra: str) -> CliResult:
    return cli(
        "declaration",
        "write-off",
        "--declaration",
        "DECL-1",
        "--amount",
        amount,
        "--reason",
        "customer gone",
        "--dry-run",
        *extra,
    )


def _write(cli: Callable[..., CliResult], amount: str, *extra: str) -> CliResult:
    return cli(
        "declaration",
        "write-off",
        "--declaration",
        "DECL-1",
        "--amount",
        amount,
        "--reason",
        "customer gone",
        *extra,
    )


class TestThePlanIsTheRun:
    def test_a_held_declaration_is_refused_by_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection").code == 0
        assert _plan(cli, "100.00").code != 0
        assert _write(cli, "100.00").code != 0

    def test_a_disputed_charge_is_refused_by_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("dispute", "open", "--declaration", "DECL-1", "--reason", "valuation").code == 0
        assert _plan(cli, "100.00").code != 0
        assert _write(cli, "100.00").code != 0

    def test_an_amount_above_the_limit_needs_the_second_approval_in_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-write-off-limit", "50.00").code == 0
        assert _plan(cli, "100.00").code != 0
        assert _write(cli, "100.00").code != 0

    def test_the_second_approval_satisfies_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-write-off-limit", "50.00").code == 0
        plan = _json(_plan(cli, "100.00", "--approved-by", "supervisor"))
        assert plan["rows"][0]["fits"] is True
        assert _write(cli, "100.00", "--approved-by", "supervisor").code == 0

    def test_the_same_actor_cannot_approve_in_either(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-write-off-limit", "50.00").code == 0
        assert _plan(cli, "100.00", "--approved-by", "tester").code != 0
        assert _write(cli, "100.00", "--approved-by", "tester").code != 0

    def test_the_plan_names_the_row_it_would_write(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        row = _json(_plan(cli, "100.00"))["rows"][0]
        assert row["written"] is False
        assert row["would_write_off"]["amount"] == "$100.00"

    def test_the_plan_writes_nothing(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _plan(cli, "100.00")
        assert _json(cli("report", "aging"))["rows"][0]["written_off"] == "$0.00"

    def test_the_plan_still_answers_the_amount_question(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        row = _json(_plan(cli, "999999.00"))["rows"][0]
        assert row["fits"] is False
        assert row["would_write_off"] is None
