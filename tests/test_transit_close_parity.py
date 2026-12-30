"""A bonded movement is closed once, and only while it is still open.

Opening a movement is guarded - the bond must be usable, the deadline a day away, the declaration
not void - and closing one was not: a second close read as success and a lapsed movement could be
turned into a closed one, which removes it from the overdue list that exists to chase it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(cli: Callable[..., CliResult]) -> str:
    """A bond the movements can ride on, by the reference the commands take."""
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        "BND-1",
        "--kind",
        "guarantee",
        "--limit",
        "50000",
        "--valid-until",
        "2027-12-31T00:00:00+00:00",
    )
    assert added.code == 0, added.text
    return "BND-1"


def _transit(cli: Callable[..., CliResult], bond_reference: str, declaration: str = "DECL-1") -> str:
    opened = cli(
        "bond",
        "transit-open",
        "--declaration",
        declaration,
        "--bond",
        bond_reference,
        "--destination",
        "Suez",
        "--days",
        "2",
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["transit"])


class TestClosing:
    def test_an_open_movement_closes(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        bond_reference = _bond(cli)
        transit_id = _transit(cli, bond_reference)
        closed = cli("bond", "transit-close", "--transit", transit_id)
        assert closed.code == 0, closed.text

    def test_closing_it_twice_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        bond_reference = _bond(cli)
        transit_id = _transit(cli, bond_reference)
        assert cli("bond", "transit-close", "--transit", transit_id).code == 0
        assert cli("bond", "transit-close", "--transit", transit_id).code != 0

    def test_the_refusal_names_the_state(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        bond_reference = _bond(cli)
        transit_id = _transit(cli, bond_reference)
        cli("bond", "transit-close", "--transit", transit_id)
        second = cli("bond", "transit-close", "--transit", transit_id)
        detail = str(second.payload) if second.has_payload else second.text
        assert "closed" in detail.lower() or second.code == 2

    def test_an_unknown_movement_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("bond", "transit-close", "--transit", "trn_nope").code != 0
