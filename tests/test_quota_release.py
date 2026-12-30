"""Handing quota room back when the consumption behind it was wrong.

Lodging consumes quota and the release that follows a void is automatic. This is
the other case: a consumption the ledger still holds but the file no longer
supports, which would leave the heading reading short for the rest of the period.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quota(cli: Callable[..., CliResult], *, limit: str = "1000") -> str:
    opened = _json(
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
            "--limit",
            limit,
            "--rate",
            "0%",
        )
    )
    return str(opened["quota"])


def _consume(cli: Callable[..., CliResult], quantity: str = "100") -> None:
    created = cli("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-1",
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        quantity,
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0


def _used(cli: Callable[..., CliResult], quota_id: str) -> str:
    return str(_json(cli("quota", "show", "--quota", quota_id))["used_quantity"])


class TestRelease:
    def test_the_room_comes_back(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        assert _used(cli, quota_id) == "100"
        released = _json(
            cli(
                "quota",
                "release",
                "--quota",
                quota_id,
                "--quantity",
                "40",
                "--reason",
                "line moved to another heading",
            )
        )
        assert released["used_quantity"] == "60"
        assert _used(cli, quota_id) == "60"

    def test_the_remaining_room_grows_by_the_same_amount(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        released = _json(
            cli("quota", "release", "--quota", quota_id, "--quantity", "40", "--reason", "correction")
        )
        assert released["remaining"] == "940"

    def test_the_whole_consumption_can_come_back(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        assert (
            cli(
                "quota", "release", "--quota", quota_id, "--quantity", "100", "--reason", "entered twice"
            ).code
            == 0
        )
        assert _used(cli, quota_id) == "0"

    def test_an_exhausted_quota_reopens(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli, limit="100")
        _consume(cli)
        assert _json(cli("quota", "show", "--quota", quota_id))["state"] == "exhausted"
        released = _json(
            cli("quota", "release", "--quota", quota_id, "--quantity", "10", "--reason", "correction")
        )
        assert released["state"] == "open"

    def test_the_release_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        assert (
            cli("quota", "release", "--quota", quota_id, "--quantity", "40", "--reason", "line moved").code
            == 0
        )
        payload = _json(cli("audit", "list", "--entity", "quota"))
        assert any(row["action"] == "release" for row in payload["rows"])


class TestRefusals:
    def test_a_reason_is_required(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        assert cli("quota", "release", "--quota", quota_id, "--quantity", "10", "--reason", "  ").code != 0

    def test_more_than_is_in_use_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        assert (
            cli("quota", "release", "--quota", quota_id, "--quantity", "500", "--reason", "correction").code
            != 0
        )
        assert _used(cli, quota_id) == "100"

    def test_a_zero_quantity_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        assert (
            cli("quota", "release", "--quota", quota_id, "--quantity", "0", "--reason", "correction").code
            != 0
        )

    def test_a_bad_quantity_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        assert (
            cli("quota", "release", "--quota", quota_id, "--quantity", "lots", "--reason", "correction").code
            != 0
        )

    def test_a_closed_quota_hands_nothing_back(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        _consume(cli)
        assert cli("quota", "close", quota_id).code == 0
        assert (
            cli("quota", "release", "--quota", quota_id, "--quantity", "10", "--reason", "correction").code
            != 0
        )

    def test_an_unknown_quota_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("quota", "release", "--quota", "NOPE", "--quantity", "1", "--reason", "x").code != 0
