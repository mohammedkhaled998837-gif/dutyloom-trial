"""Retiring a bond once nothing is riding on it.

A facility the broker is finished with has to stop being offered room to new deferrals, and it
is refused while anything is still deferred under it or a bonded movement it backs is open.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(cli: Callable[..., CliResult], reference: str = "BOND-1", limit: str = "5000") -> None:
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        reference,
        "--kind",
        "surety",
        "--limit",
        limit,
        "--valid-until",
        "2027-01-01T00:00:00Z",
    )
    assert added.code == 0, added.text


class TestClose:
    def test_a_bond_with_nothing_deferred_closes(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        payload = _json(cli("bond", "close", "BOND-1", "--reason", "moved to another surety"))
        assert payload["state"] == "closed"

    def test_a_closed_bond_offers_no_room(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        cli("bond", "close", "BOND-1", "--reason", "moved to another surety")
        payload = _json(cli("bond", "show", "BOND-1"))
        assert payload["state"] == "closed"
        assert payload["usable"] is False

    def test_closing_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        cli("bond", "close", "BOND-1", "--reason", "moved to another surety")
        rows = _json(cli("audit", "list", "--entity", "bond"))["rows"]
        assert any(row["action"] == "close" for row in rows)


class TestClosable:
    def test_a_free_bond_is_closable(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _bond(cli)
        result = cli("bond", "closable", "BOND-1")
        assert result.code == 0
        assert result.payload is not None
        assert result.payload["closable"] is True

    def test_a_bond_holding_duty_says_what_is_deferred(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert (
            cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "600").code == 0
        )
        result = cli("bond", "closable", "BOND-1")
        assert result.payload is not None
        assert result.payload["closable"] is False
        assert result.payload["deferred"] == "$600.00"
        assert result.code != 0


class TestRefusals:
    def test_deferred_duty_refuses_the_close(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert (
            cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "600").code == 0
        )
        assert cli("bond", "close", "BOND-1", "--reason", "moved to another surety").code != 0

    def test_a_close_without_a_reason_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        assert cli("bond", "close", "BOND-1", "--reason", "   ").code != 0

    def test_closing_twice_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _bond(cli)
        assert cli("bond", "close", "BOND-1", "--reason", "no longer needed").code == 0
        assert cli("bond", "close", "BOND-1", "--reason", "no longer needed").code != 0

    def test_an_unknown_bond_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("bond", "close", "BOND-404", "--reason", "no longer needed").code != 0
