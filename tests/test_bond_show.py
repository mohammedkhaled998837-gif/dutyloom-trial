"""``bond show``: one facility, its headroom and how long it has left."""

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


def _bond(cli: Callable[..., CliResult], *, limit: str = "5000", days: int = 200) -> str:
    valid_until = (datetime.now(tz=UTC) + timedelta(days=days)).isoformat()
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
        limit,
        "--valid-until",
        valid_until,
    )
    assert added.code == 0, added.text
    return "BND-1"


class TestShowBond:
    def test_a_fresh_facility_has_all_its_headroom(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        payload = _json(cli("bond", "show", "BND-1"))
        assert payload["reference"] == "BND-1"
        assert payload["trader"] == "ACME"
        assert payload["limit"] == "$5,000.00"
        assert payload["used"] == "$0.00"
        assert payload["available"] == "$5,000.00"
        assert payload["usable"] is True

    def test_the_days_left_are_counted(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _bond(cli, days=30)
        payload = _json(cli("bond", "show", "BND-1"))
        assert payload["days_left"] == 30

    def test_what_is_deferred_shows_as_used(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        deferred = cli("bond", "defer", "--bond", "BND-1", "--declaration", "DECL-1", "--amount", "300")
        assert deferred.code == 0, deferred.text
        payload = _json(cli("bond", "show", "BND-1"))
        assert payload["used"] == "$300.00"
        assert payload["available"] == "$4,700.00"

    def test_a_settled_deferral_gives_the_headroom_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert cli("bond", "defer", "--bond", "BND-1", "--declaration", "DECL-1", "--amount", "300").code == 0
        assert cli("bond", "settle", "--bond", "BND-1", "--amount", "300").code == 0
        payload = _json(cli("bond", "show", "BND-1"))
        assert payload["used"] == "$0.00"
        assert payload["available"] == "$5,000.00"

    def test_an_expired_facility_is_not_usable(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli, days=-10)
        payload = _json(cli("bond", "show", "BND-1"))
        assert payload["usable"] is False
        assert payload["days_left"] < 0

    def test_an_unknown_reference_is_an_error(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("bond", "show", "BND-NOPE").code != 0

    def test_a_facility_with_no_movements_says_so(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        payload = _json(cli("bond", "show", "BND-1"))
        assert payload["open_transits"] == 0
        assert payload["overdue_transits"] == 0
        assert payload["transits"] == []

    def test_a_bonded_movement_under_the_facility_is_listed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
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
            "20",
        )
        assert opened.code == 0, opened.text
        payload = _json(cli("bond", "show", "BND-1"))
        assert payload["open_transits"] == 1
        assert payload["overdue_transits"] == 0
        assert payload["transits"][0]["destination"] == "SUDAN"

    def test_a_closed_movement_leaves_the_facility(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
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
            "5",
        )
        assert opened.code == 0, opened.text
        transit_id = str(opened.payload["rows"][0]["id"])
        assert _json(cli("bond", "show", "BND-1"))["open_transits"] == 1
        assert cli("bond", "transit-close", "--transit", transit_id).code == 0
        payload = _json(cli("bond", "show", "BND-1"))
        assert payload["open_transits"] == 0
        assert payload["transits"] == []


class TestListHeadroom:
    def test_the_list_carries_the_room_and_the_days(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli, days=45)
        payload = _json(cli("bond", "list"))
        row = payload["rows"][0]
        assert row["available"] == "$5,000.00"
        assert row["days_left"] == 45
        assert row["usable"] is True

    def test_an_expired_facility_reads_as_unusable_in_the_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli, days=-3)
        payload = _json(cli("bond", "list"))
        row = payload["rows"][0]
        assert row["usable"] is False
        assert row["days_left"] == -3
