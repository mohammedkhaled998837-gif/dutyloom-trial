"""``licence revoke``: a permission the authority took back."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _licence(cli: Callable[..., CliResult], *, reference: str = "LIC-1", trader: str = "ACME") -> str:
    added = cli(
        "licence",
        "add",
        "--trader",
        trader,
        "--heading",
        "2202.10",
        "--authority",
        "FOOD-AUTH-2",
        "--reference",
        reference,
        "--from",
        "2026-01-01",
        "--to",
        "2027-12-31",
    )
    assert added.code == 0, added.text
    return str(added.first()["id"])


class TestRevoke:
    def test_a_licence_can_be_revoked_with_a_reason(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _licence(cli)
        revoked = _json(cli("licence", "revoke", "--licence", licence_id, "--reason", "quota withdrawn"))
        assert revoked["revoked"] is True
        assert revoked["revoke_reason"] == "quota withdrawn"
        assert revoked["usable"] is False

    def test_the_dates_stay_as_issued(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        licence_id = _licence(cli)
        revoked = _json(cli("licence", "revoke", "--licence", licence_id, "--reason", "withdrawn"))
        assert revoked["valid_from"] == "2026-01-01"
        assert revoked["valid_to"] == "2027-12-31"
        assert revoked["expired"] is False

    def test_a_revoked_licence_no_longer_covers_its_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-R", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-R",
            "--heading",
            "2202.10",
            "--description",
            "Cans",
            "--quantity",
            "1",
            "--unit-price",
            "10",
            "--origin",
            "DE",
            "--licence",
            "LIC-9",
        )
        assert added.code == 0, added.text
        assert _json(cli("declaration", "check", "--declaration", "DECL-R"))["ready"] is True
        rows = _json(cli("licence", "list"))["rows"]
        licence_id = str(rows[0]["id"])
        assert cli("licence", "revoke", "--licence", licence_id, "--reason", "withdrawn").code == 0
        result = cli("declaration", "check", "--declaration", "DECL-R")
        assert result.code == 1
        assert "licence_line_1" in result.payload["failed"]

    def test_a_revoked_licence_shows_as_a_gap(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        rows = _json(cli("licence", "list"))["rows"]
        licence_id = str(rows[0]["id"])
        assert cli("licence", "revoke", "--licence", licence_id, "--reason", "withdrawn").code == 0
        payload = _json(cli("report", "licence-gaps"))
        assert payload["gaps"] == 1
        assert "revoked" in str(payload["rows"][0]["reason"])

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        licence_id = _licence(cli)
        assert cli("licence", "revoke", "--licence", licence_id, "--reason", "  ").code != 0
        assert _json(cli("licence", "show", "--licence", licence_id))["revoked"] is False

    def test_revoking_twice_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        licence_id = _licence(cli)
        assert cli("licence", "revoke", "--licence", licence_id, "--reason", "withdrawn").code == 0
        assert cli("licence", "revoke", "--licence", licence_id, "--reason", "again").code != 0

    def test_the_revocation_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _licence(cli)
        assert cli("licence", "revoke", "--licence", licence_id, "--reason", "withdrawn").code == 0
        rows = _json(cli("audit", "list", "--entity", "licence"))["rows"]
        assert any(row["action"] == "revoke" and row["entity_id"] == licence_id for row in rows)
