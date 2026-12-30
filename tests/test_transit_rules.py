"""Bonded movements meet the bond, the declaration and the void.

A transit movement ties a declaration to a bond until it is closed. Nothing used to
stop a movement opening on someone else's bond, a second movement opening on the
same declaration, or a declaration being voided while its goods were still moving
under bond.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _bond(cli: Callable[..., CliResult], trader: str = "ACME", reference: str = "BOND-T") -> None:
    assert (
        cli(
            "bond",
            "add",
            "--trader",
            trader,
            "--reference",
            reference,
            "--kind",
            "guarantee",
            "--limit",
            "5000",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        ).code
        == 0
    )


def _open(cli: Callable[..., CliResult], destination: str = "SA") -> CliResult:
    return cli(
        "bond",
        "transit-open",
        "--declaration",
        "DECL-1",
        "--bond",
        "BOND-T",
        "--destination",
        destination,
        "--days",
        "10",
    )


class TestOpening:
    def test_a_movement_opens_on_the_declarations_own_bond(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        opened = _open(cli)
        assert opened.code == 0, opened.text
        assert len(cli("bond", "transit-list").rows()) == 1

    def test_another_traders_bond_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("trader", "add", "--code", "OTHER", "--name", "Other Ltd").code == 0
        _bond(cli, trader="OTHER", reference="BOND-O")
        refused = cli(
            "bond",
            "transit-open",
            "--declaration",
            "DECL-1",
            "--bond",
            "BOND-O",
            "--destination",
            "SA",
            "--days",
            "10",
        )
        assert refused.code != 0
        assert cli("bond", "transit-list").rows() == []

    def test_a_second_movement_on_one_declaration_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert _open(cli).code == 0
        assert _open(cli, destination="JO").code != 0
        assert len(cli("bond", "transit-list").rows()) == 1


class TestVoiding:
    def test_a_declaration_with_goods_under_bond_cannot_be_voided(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert _open(cli).code == 0
        refused = cli("declaration", "void", "--declaration", "DECL-1", "--reason", "duplicate")
        assert refused.code != 0

    def test_after_the_movement_closes_the_void_is_allowed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        opened = _open(cli)
        assert opened.code == 0, opened.text
        movement = opened.first()
        assert cli("bond", "transit-close", "--transit", str(movement["id"])).code == 0
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "duplicate").code == 0
