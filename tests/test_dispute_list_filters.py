"""The dispute queue with ages and declarations.

A queue without ages is a list of names: one raised this morning and one that has
been sitting for a month look the same, and the second is the one that matters.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _dispute(cli: Callable[..., CliResult]) -> str:
    opened = cli("dispute", "open", "--declaration", "DECL-1", "--reason", "duty looks wrong")
    assert opened.code == 0, opened.text
    return str(opened.payload["rows"][0]["id"])


class TestList:
    def test_an_open_dispute_carries_its_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _dispute(cli)
        payload = _json(cli("dispute", "list"))
        assert payload["open"] == 1
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["days_open"] == 0

    def test_a_settled_dispute_leaves_the_default_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _dispute(cli)
        assert cli("dispute", "settle", "--dispute", dispute_id, "--resolution", "reassessed").code == 0
        assert _json(cli("dispute", "list"))["open"] == 0
        assert _json(cli("dispute", "list", "--all"))["open"] == 1

    def test_the_trader_filter_narrows_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _dispute(cli)
        assert cli("trader", "add", "--code", "BETA", "--name", "Beta Ltd").code == 0
        assert _json(cli("dispute", "list", "--trader", "BETA"))["open"] == 0
        assert _json(cli("dispute", "list", "--trader", "ACME"))["open"] == 1

    def test_the_limit_caps_the_list(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _dispute(cli)
        assert _json(cli("dispute", "list", "--limit", "0"))["open"] == 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("dispute", "list", "--trader", "NOPE").code != 0

    def test_an_empty_ledger_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("dispute", "list"))
        assert payload["rows"] == []
        assert payload["open"] == 0
