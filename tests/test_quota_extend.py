"""``quota show`` and ``quota extend``: one ceiling, and its period moved."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quota(cli: Callable[..., CliResult], *, period_to: str = "2026-12-31", limit: str = "1000") -> str:
    opened = cli(
        "quota",
        "open",
        "--heading",
        "8471.30",
        "--from",
        "2026-01-01",
        "--to",
        period_to,
        "--limit",
        limit,
        "--rate",
        "0%",
    )
    assert opened.code == 0, opened.text
    return str(opened.first()["id"])


class TestShowQuota:
    def test_a_fresh_quota_has_all_its_room(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        payload = _json(cli("quota", "show", "--quota", quota_id))
        assert payload["heading"] == "8471.30"
        assert payload["exhausted"] is False
        assert payload["days_left"] >= 0
        assert payload["remaining"] != "0.000"

    def test_an_unknown_quota_is_an_error(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("quota", "show", "--quota", "qta-NOPE").code != 0


class TestExtendQuota:
    def test_the_last_day_moves_forward(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        extended = _json(cli("quota", "extend", "--quota", quota_id, "--to", "2027-06-30"))
        assert extended["period_end"] == "2027-06-30"
        assert extended["period_start"] == "2026-01-01"

    def test_the_usage_is_kept(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        before = _json(cli("quota", "show", "--quota", quota_id))["used_quantity"]
        assert cli("quota", "extend", "--quota", quota_id, "--to", "2027-06-30").code == 0
        assert _json(cli("quota", "show", "--quota", quota_id))["used_quantity"] == before

    def test_an_extension_cannot_shorten_the_period(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "extend", "--quota", quota_id, "--to", "2026-06-30").code != 0
        assert _json(cli("quota", "show", "--quota", quota_id))["period_end"] == "2026-12-31"

    def test_the_same_last_day_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "extend", "--quota", quota_id, "--to", "2026-12-31").code != 0

    def test_a_bad_date_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "extend", "--quota", quota_id, "--to", "not-a-date").code != 0

    def test_a_closed_quota_cannot_be_extended(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "close", quota_id).code == 0
        assert cli("quota", "extend", "--quota", quota_id, "--to", "2027-06-30").code != 0

    def test_the_extension_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "extend", "--quota", quota_id, "--to", "2027-06-30").code == 0
        rows = _json(cli("audit", "list", "--entity", "quota"))["rows"]
        assert any(row["action"] == "extend" and row["entity_id"] == quota_id for row in rows)
