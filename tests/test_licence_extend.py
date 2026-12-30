"""``licence show`` and ``licence extend``: a dated permission, and its renewal."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _add(
    cli: Callable[..., CliResult],
    seeded: dict[str, str],
    *,
    valid_from: str = "2026-01-01",
    valid_to: str = "2026-12-31",
) -> str:
    added = cli(
        "licence",
        "add",
        "--trader",
        "ACME",
        "--heading",
        "2202.10",
        "--authority",
        "Customs",
        "--reference",
        "LIC-1",
        "--from",
        valid_from,
        "--to",
        valid_to,
    )
    assert added.code == 0, added.text
    return str(added.first()["id"])


class TestShowLicence:
    def test_a_licence_reads_with_its_trader_and_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _add(cli, seeded)
        payload = _json(cli("licence", "show", "--licence", licence_id))
        assert payload["trader"] == "ACME"
        assert payload["heading"] == "2202.10"
        assert payload["reference"] == "LIC-1"
        assert payload["valid_to"] == "2026-12-31"

    def test_an_expired_licence_says_so(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        licence_id = _add(cli, seeded, valid_from="2025-01-01", valid_to="2025-12-31")
        payload = _json(cli("licence", "show", "--licence", licence_id))
        assert payload["expired"] is True
        assert int(payload["days_left"]) < 0

    def test_an_unknown_licence_is_an_error(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("licence", "show", "--licence", "lic-NOPE").code != 0


class TestExtend:
    def test_the_last_day_moves_forward(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        licence_id = _add(cli, seeded)
        extended = _json(cli("licence", "extend", "--licence", licence_id, "--to", "2027-12-31"))
        assert extended["valid_to"] == "2027-12-31"
        assert extended["valid_from"] == "2026-01-01"
        assert _json(cli("licence", "show", "--licence", licence_id))["valid_to"] == "2027-12-31"

    def test_an_expired_licence_can_be_renewed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _add(cli, seeded, valid_from="2025-01-01", valid_to="2025-12-31")
        renewed = _json(cli("licence", "extend", "--licence", licence_id, "--to", "2027-06-30"))
        assert renewed["expired"] is False
        assert renewed["valid_to"] == "2027-06-30"

    def test_an_extension_cannot_shorten_the_licence(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _add(cli, seeded)
        assert cli("licence", "extend", "--licence", licence_id, "--to", "2026-06-30").code != 0
        assert _json(cli("licence", "show", "--licence", licence_id))["valid_to"] == "2026-12-31"

    def test_the_same_last_day_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _add(cli, seeded)
        assert cli("licence", "extend", "--licence", licence_id, "--to", "2026-12-31").code != 0

    def test_a_bad_date_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        licence_id = _add(cli, seeded)
        assert cli("licence", "extend", "--licence", licence_id, "--to", "not-a-date").code != 0

    def test_the_extension_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licence_id = _add(cli, seeded)
        assert cli("licence", "extend", "--licence", licence_id, "--to", "2027-12-31").code == 0
        rows = _json(cli("audit", "list"))["rows"]
        assert any(row["action"] == "extend" and row["entity_id"] == licence_id for row in rows)
