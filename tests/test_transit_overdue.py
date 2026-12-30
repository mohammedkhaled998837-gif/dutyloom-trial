"""Bonded movements past their deadline.

A movement that misses its deadline is a bonded journey the authority will ask about,
and it has to be findable before anybody asks.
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


def _bond(cli: Callable[..., CliResult]) -> None:
    valid_until = (datetime.now(tz=UTC) + timedelta(days=200)).isoformat()
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        "BND-1",
        "--kind",
        "surety",
        "--limit",
        "5000",
        "--valid-until",
        valid_until,
    )
    assert added.code == 0, added.text


def _transit(cli: Callable[..., CliResult], *, days: int = 10) -> str:
    opened = cli(
        "bond",
        "transit-open",
        "--bond",
        "BND-1",
        "--declaration",
        "DECL-1",
        "--destination",
        "SUDAN",
        "--days",
        str(days),
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["rows"][0]["id"])


class TestOverdue:
    def test_an_open_movement_inside_its_deadline_is_not_overdue(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        _transit(cli, days=10)
        payload = _json(cli("bond", "transit-overdue"))
        assert payload["count"] == 0
        assert payload["overdue"] == 0

    def test_a_closed_movement_is_not_overdue(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        transit_id = _transit(cli, days=10)
        assert cli("bond", "transit-close", "--transit", transit_id).code == 0
        assert _json(cli("bond", "transit-overdue"))["count"] == 0

    def test_the_report_answers_with_counts_and_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        _transit(cli, days=10)
        payload = _json(cli("bond", "transit-overdue"))
        assert payload["count"] == len(payload["rows"])
        assert payload["overdue"] == payload["count"]

    def test_the_list_is_empty_on_an_empty_ledger(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("bond", "transit-overdue"))
        assert payload["rows"] == []
        assert payload["overdue"] == 0
