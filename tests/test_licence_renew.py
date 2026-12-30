"""Renewing a licence onto the paper the authority reissued.

A renewal is new paper, not an edit: it carries its own reference and period and
points back at what it replaces. Extending the old row would rewrite a document
that was issued to somebody.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _licence_id(cli: Callable[..., CliResult], reference: str = "LIC-9") -> str:
    payload = _json(cli("licence", "list"))
    for row in payload["rows"]:
        if row["reference"] == reference:
            return str(row["id"])
    raise AssertionError(f"no licence {reference}")


def _renew(
    cli: Callable[..., CliResult],
    licence_id: str,
    *,
    reference: str = "LIC-10",
    valid_from: str = "2027-01-01",
    valid_to: str = "2027-12-31",
) -> CliResult:
    return cli(
        "licence",
        "renew",
        "--licence",
        licence_id,
        "--reference",
        reference,
        "--from",
        valid_from,
        "--to",
        valid_to,
    )


class TestRenew:
    def test_the_new_paper_carries_its_own_reference(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        renewed = _json(_renew(cli, _licence_id(cli)))
        assert renewed["reference"] == "LIC-10"
        assert renewed["valid_from"] == "2027-01-01"
        assert renewed["valid_to"] == "2027-12-31"

    def test_the_trader_heading_and_authority_stay(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        original = _json(cli("licence", "show", "--licence", _licence_id(cli)))
        renewed = _json(_renew(cli, _licence_id(cli)))
        assert renewed["trader_id"] == original["trader_id"]
        assert renewed["heading_id"] == original["heading_id"]
        assert renewed["authority"] == original["authority"]

    def test_the_renewal_points_back_at_what_it_replaces(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _licence_id(cli)
        renewed = _json(_renew(cli, licence_id))
        assert renewed["renews_id"] == licence_id

    def test_the_old_licence_is_left_as_it_was(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _licence_id(cli)
        assert _renew(cli, licence_id).code == 0
        original = _json(cli("licence", "show", "--licence", licence_id))
        assert original["valid_to"] == "2026-12-31"
        assert original["renews_id"] is None

    def test_the_renewal_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _renew(cli, _licence_id(cli)).code == 0
        payload = _json(cli("audit", "list", "--entity", "licence"))
        assert any(row["action"] == "renew" for row in payload["rows"])


class TestRefusals:
    def test_a_revoked_licence_is_not_renewed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _licence_id(cli)
        assert (
            cli("licence", "revoke", "--licence", licence_id, "--reason", "authority withdrew it").code == 0
        )
        assert _renew(cli, licence_id).code != 0

    def test_a_taken_reference_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _renew(cli, _licence_id(cli), reference="LIC-9").code != 0

    def test_a_renewal_that_starts_before_the_old_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _renew(cli, _licence_id(cli), valid_from="2025-01-01").code != 0

    def test_a_renewal_that_does_not_outlast_the_old_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _renew(cli, _licence_id(cli), valid_to="2026-06-30").code != 0

    def test_a_backwards_period_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _renew(cli, _licence_id(cli), valid_from="2028-01-01", valid_to="2027-01-01").code != 0

    def test_an_unknown_licence_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _renew(cli, "lic-NOPE").code != 0


class TestTheRenewalIsWhatCoversTheHeading:
    def test_the_renewed_licence_covers_a_day_the_old_one_does_not(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        renewed = _json(_renew(cli, _licence_id(cli)))
        shown = _json(cli("licence", "show", "--licence", renewed["id"]))
        assert shown["valid_to"] == "2027-12-31"
        assert shown["renewed_from"] == "LIC-9"
