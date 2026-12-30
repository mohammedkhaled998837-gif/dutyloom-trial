"""Moving deferred duty between two bonds of the same trader.

A bond fills up while another facility sits empty, or one is about to expire with
the goods still moving. The draw is the same duty either way, so it moves rather
than being settled and drawn again.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(
    cli: Callable[..., CliResult],
    reference: str,
    *,
    limit: str = "5000",
    valid_until: str = "2027-01-01T00:00:00Z",
) -> None:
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
        valid_until,
    )
    assert added.code == 0, added.text


def _defer(cli: Callable[..., CliResult], bond: str, amount: str = "600") -> CliResult:
    return cli("bond", "defer", "--bond", bond, "--declaration", "DECL-1", "--amount", amount)


def _transfer(cli: Callable[..., CliResult], amount: str = "600", **kwargs: str) -> CliResult:
    source = kwargs.get("source", "BOND-1")
    target = kwargs.get("target", "BOND-2")
    return cli(
        "bond",
        "transfer",
        "--from",
        source,
        "--to",
        target,
        "--declaration",
        "DECL-1",
        "--amount",
        amount,
    )


def _used(cli: Callable[..., CliResult], reference: str) -> str:
    return str(_json(cli("bond", "show", reference))["used"])


class TestTransfer:
    def test_the_room_leaves_the_old_bond(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        _bond(cli, "BOND-2")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli).code == 0
        assert _used(cli, "BOND-1") == "$0.00"

    def test_the_room_arrives_on_the_new_bond(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        _bond(cli, "BOND-2")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli).code == 0
        assert _used(cli, "BOND-2") == "$600.00"

    def test_part_of_a_draw_can_move(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _bond(cli, "BOND-1")
        _bond(cli, "BOND-2")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli, "250").code == 0
        assert _used(cli, "BOND-1") == "$350.00"
        assert _used(cli, "BOND-2") == "$250.00"

    def test_settling_the_moved_duty_frees_the_new_bond(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        _bond(cli, "BOND-2")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli).code == 0
        assert cli("bond", "settle", "--bond", "BOND-2", "--amount", "600").code == 0
        assert _used(cli, "BOND-2") == "$0.00"

    def test_the_move_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        _bond(cli, "BOND-2")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli).code == 0
        payload = _json(cli("audit", "list", "--entity", "bond"))
        assert any(row["action"] == "update" for row in payload["rows"])


class TestRefusals:
    def test_more_than_the_declaration_holds_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        _bond(cli, "BOND-2")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli, "900").code != 0
        assert _used(cli, "BOND-1") == "$600.00"

    def test_a_target_without_room_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        _bond(cli, "BOND-2", limit="100")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli).code != 0

    def test_two_bonds_of_different_traders_do_not_mix(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        assert cli("trader", "add", "--code", "BETA", "--name", "Beta Ltd").code == 0
        assert (
            cli(
                "bond",
                "add",
                "--trader",
                "BETA",
                "--reference",
                "BOND-2",
                "--kind",
                "surety",
                "--limit",
                "5000",
                "--valid-until",
                "2027-01-01T00:00:00Z",
            ).code
            == 0
        )
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli).code != 0

    def test_the_same_bond_twice_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli, target="BOND-1").code != 0

    def test_an_expired_target_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-1")
        _bond(cli, "BOND-2", valid_until="2025-01-01T00:00:00Z")
        assert _defer(cli, "BOND-1").code == 0
        assert _transfer(cli).code != 0
