"""``bond transit-extend``: pushing a bonded movement's deadline out."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(cli: Callable[..., CliResult]) -> None:
    valid_until = (datetime.now(tz=UTC) + timedelta(days=200)).isoformat()
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        "BND-1",
        "--kind",
        "surety",
        "--limit",
        "5000",
        "--valid-until",
        valid_until,
    )
    assert added.code == 0, added.text


def _transit(cli: Callable[..., CliResult], *, days: int = 10) -> str:
    opened = cli(
        "bond",
        "transit-open",
        "--bond",
        "BND-1",
        "--declaration",
        "DECL-1",
        "--destination",
        "SUDAN",
        "--days",
        str(days),
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["rows"][0]["id"])


class TestExtend:
    def test_the_deadline_moves_forward(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _bond(cli)
        transit_id = _transit(cli, days=10)
        before = _json(cli("bond", "show", "BND-1"))["transits"][0]["deadline_at"]
        extended = _json(
            cli("bond", "transit-extend", "--transit", transit_id, "--days", "5", "--reason", "port strike")
        )
        assert extended["deadline_at"] != before
        assert extended["state"] == "open"

    def test_the_extension_is_five_days_later(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        transit_id = _transit(cli, days=10)
        before = _json(cli("bond", "show", "BND-1"))["transits"][0]["deadline_at"]
        extended = _json(
            cli("bond", "transit-extend", "--transit", transit_id, "--days", "5", "--reason", "port strike")
        )
        start = datetime.fromisoformat(str(before))
        end = datetime.fromisoformat(str(extended["deadline_at"]))
        assert (end - start) == timedelta(days=5)

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _bond(cli)
        transit_id = _transit(cli)
        assert (
            cli("bond", "transit-extend", "--transit", transit_id, "--days", "5", "--reason", " ").code != 0
        )

    def test_a_negative_extension_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        transit_id = _transit(cli)
        result = cli("bond", "transit-extend", "--transit", transit_id, "--days", "-3", "--reason", "mistake")
        assert result.code != 0

    def test_a_closed_movement_has_no_deadline_to_move(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        transit_id = _transit(cli)
        assert cli("bond", "transit-close", "--transit", transit_id).code == 0
        result = cli("bond", "transit-extend", "--transit", transit_id, "--days", "5", "--reason", "too late")
        assert result.code != 0

    def test_the_movement_stays_open_in_the_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        transit_id = _transit(cli)
        assert (
            cli(
                "bond",
                "transit-extend",
                "--transit",
                transit_id,
                "--days",
                "7",
                "--reason",
                "weather",
            ).code
            == 0
        )
        listed = _json(cli("bond", "transit-list"))
        assert listed["count"] == 1
        assert listed["rows"][0]["id"] == transit_id

    def test_an_unknown_movement_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli("bond", "transit-extend", "--transit", "trn-NOPE", "--days", "5", "--reason", "x").code != 0
        )
