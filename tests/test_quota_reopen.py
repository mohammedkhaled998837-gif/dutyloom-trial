"""Opening a closed quota again.

Closing a quota stops new lines using it and the close is usually right. It is
sometimes wrong, and without a way back the only cure is a second quota for the
same heading, which splits the usage across two rows.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quota(cli: Callable[..., CliResult], *, valid_to: str = "2026-12-31", limit: str = "1000") -> str:
    opened = _json(
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--from",
            "2026-01-01",
            "--to",
            valid_to,
            "--limit",
            limit,
            "--rate",
            "0%",
        )
    )
    return str(opened["quota"])


class TestReopen:
    def test_a_closed_quota_opens_again(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "close", quota_id).code == 0
        reopened = _json(cli("quota", "reopen", "--quota", quota_id, "--reason", "closed the wrong heading"))
        assert reopened["state"] == "open"

    def test_the_room_is_the_same_as_before(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "close", quota_id).code == 0
        reopened = _json(cli("quota", "reopen", "--quota", quota_id, "--reason", "wrong heading"))
        assert reopened["remaining"] == "1,000"

    def test_a_reopened_quota_can_be_used_again(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "close", quota_id).code == 0
        assert cli("quota", "reopen", "--quota", quota_id, "--reason", "wrong heading").code == 0
        assert cli("quota", "release", "--quota", quota_id, "--quantity", "1", "--reason", "x").code != 0

    def test_the_reopening_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "close", quota_id).code == 0
        assert cli("quota", "reopen", "--quota", quota_id, "--reason", "wrong heading").code == 0
        payload = _json(cli("audit", "list", "--entity", "quota"))
        assert any(row["action"] == "reopen" for row in payload["rows"])


class TestRefusals:
    def test_a_reason_is_required(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "close", quota_id).code == 0
        assert cli("quota", "reopen", "--quota", quota_id, "--reason", "  ").code != 0

    def test_an_open_quota_is_not_reopened(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert cli("quota", "reopen", "--quota", quota_id, "--reason", "why not").code != 0

    def test_a_quota_whose_period_ended_stays_shut(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli, valid_to="2026-01-31")
        assert cli("quota", "close", quota_id).code == 0
        assert cli("quota", "reopen", "--quota", quota_id, "--reason", "old period").code != 0

    def test_an_unknown_quota_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("quota", "reopen", "--quota", "NOPE", "--reason", "x").code != 0
