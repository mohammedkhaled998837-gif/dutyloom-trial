"""Renewing a bond: the same facility on new paper.

A surety is renewed every year or two and the duty deferred under it does not go
away on the day the old paper expires. The successor carries the outstanding
draws, and the old bond closes holding nothing, so the pair never reads as two
facilities carrying the same charge.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _bond(
    cli: Callable[..., CliResult],
    *,
    reference: str = "BOND-1",
    limit: str = "5000",
    valid_until: str = "2027-01-01T00:00:00Z",
) -> CliResult:
    return cli(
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


def _renew(
    cli: Callable[..., CliResult],
    *,
    bond: str = "BOND-1",
    reference: str = "BOND-2",
    valid_until: str = "2029-01-01T00:00:00Z",
    limit: str | None = None,
) -> CliResult:
    argv = ["bond", "renew", "--bond", bond, "--reference", reference, "--valid-until", valid_until]
    if limit is not None:
        argv += ["--limit", limit]
    return cli(*argv)


def _bond_row(cli: Callable[..., CliResult], reference: str) -> dict[str, Any]:
    payload = cli("bond", "show", reference).payload
    assert payload is not None
    return payload


class TestRenew:
    def test_the_successor_takes_the_same_trader_and_kind(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        renewed = _renew(cli)
        assert renewed.code == 0, renewed.text
        assert renewed.payload is not None
        assert renewed.payload["kind"] == "surety"
        assert renewed.payload["trader_id"] == _bond_row(cli, "BOND-1")["trader_id"]

    def test_the_new_expiry_is_the_one_asked_for(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli).code == 0
        assert _bond_row(cli, "BOND-2")["valid_until"].startswith("2029-01-01T00:00:00")

    def test_the_limit_is_carried_when_none_is_given(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli).code == 0
        assert _bond_row(cli, "BOND-2")["limit"] == "$5,000.00"

    def test_a_bigger_limit_is_taken(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli, limit="9000").code == 0
        assert _bond_row(cli, "BOND-2")["limit"] == "$9,000.00"

    def test_the_old_bond_closes(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli).code == 0
        assert _bond_row(cli, "BOND-1")["state"] == "closed"

    def test_the_two_bonds_point_at_each_other(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli).code == 0
        old = _bond_row(cli, "BOND-1")
        new = _bond_row(cli, "BOND-2")
        assert old["renewed_by_id"] == new["id"]
        assert new["renews_id"] == old["id"]


class TestCarriedDuty:
    def test_a_deferred_draw_moves_to_the_successor(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert (
            cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "600").code == 0
        )
        assert _renew(cli).code == 0
        assert _bond_row(cli, "BOND-2")["used"] == "$600.00"
        assert _bond_row(cli, "BOND-1")["used"] == "$0.00"

    def test_settling_after_a_renewal_frees_the_successor(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert (
            cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "600").code == 0
        )
        assert _renew(cli).code == 0
        assert cli("bond", "settle", "--bond", "BOND-2", "--amount", "600").code == 0
        assert _bond_row(cli, "BOND-2")["used"] == "$0.00"

    def test_a_limit_below_the_carried_duty_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert (
            cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "600").code == 0
        )
        assert _renew(cli, limit="500").code != 0
        assert _bond_row(cli, "BOND-1")["state"] != "closed"

    def test_an_exhausted_successor_says_so(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _bond(cli, limit="600").code == 0
        assert (
            cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "600").code == 0
        )
        assert _renew(cli, limit="600").code == 0
        assert _bond_row(cli, "BOND-2")["state"] == "exhausted"


class TestRefusals:
    def test_a_renewal_that_does_not_outlast_the_old_bond_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli, valid_until="2027-01-01T00:00:00Z").code != 0

    def test_a_taken_reference_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert _bond(cli, reference="BOND-2").code == 0
        assert _renew(cli).code != 0

    def test_a_bond_cannot_be_renewed_twice(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli).code == 0
        assert _renew(cli, bond="BOND-1", reference="BOND-3").code != 0

    def test_an_unknown_bond_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _renew(cli, bond="NOPE").code != 0

    def test_a_bad_instant_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli, valid_until="next year").code != 0

    def test_the_renewal_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _bond(cli).code == 0
        assert _renew(cli).code == 0
        payload = cli("audit", "list", "--entity", "bond").payload
        assert payload is not None
        actions = [row["action"] for row in payload["rows"]]
        assert "renew" in actions
