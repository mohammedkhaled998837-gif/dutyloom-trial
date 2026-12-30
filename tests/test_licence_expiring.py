"""Licences that are about to stop.

A licence is the only thing that makes a restricted heading clearable, so the list
that matters is what stops and when, far enough ahead to start the application.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _licence(cli: Callable[..., CliResult], reference: str, valid_to: str) -> None:
    added = cli(
        "licence",
        "add",
        "--trader",
        "ACME",
        "--heading",
        "2202.10",
        "--authority",
        "FOOD-AUTH-2",
        "--reference",
        reference,
        "--from",
        "2026-01-01",
        "--to",
        valid_to,
    )
    assert added.code == 0, added.text


class TestExpiring:
    def test_a_licence_inside_the_window_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("licence", "expiring", "--within-days", "30"))
        assert payload["count"] == 1
        assert payload["rows"][0]["reference"] == "LIC-9"

    def test_a_licence_outside_the_window_is_not(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _licence(cli, "LIC-10", "2028-12-31")
        payload = _json(cli("licence", "expiring", "--within-days", "30"))
        references = [row["reference"] for row in payload["rows"]]
        assert "LIC-10" not in references

    def test_a_wider_window_takes_more(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _licence(cli, "LIC-10", "2027-06-30")
        assert _json(cli("licence", "expiring", "--within-days", "30"))["count"] == 1
        assert _json(cli("licence", "expiring", "--within-days", "400"))["count"] == 2

    def test_a_lapsed_licence_is_counted_separately(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _licence(cli, "LIC-10", "2026-01-31")
        payload = _json(cli("licence", "expiring", "--within-days", "30"))
        assert payload["lapsed"] == 1

    def test_a_revoked_licence_stays_out(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("licence", "list"))
        licence_id = str(payload["rows"][0]["id"])
        assert cli("licence", "revoke", "--licence", licence_id, "--reason", "withdrawn").code == 0
        assert _json(cli("licence", "expiring", "--within-days", "30"))["count"] == 0

    def test_a_negative_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("licence", "expiring", "--within-days", "-5").code != 0
