"""``report actor-workload``: who did the work, and what kind of work it was."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-W") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptop",
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


class TestWorkload:
    def test_the_seeded_book_already_has_one_actor(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "actor-workload"))
        assert payload["actors"] == 1
        assert payload["events"] > 0

    def test_an_actor_appears_with_their_events(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("report", "actor-workload"))
        assert payload["actors"] == 1
        row = payload["rows"][0]
        assert row["events"] > 0
        assert row["by_action"]

    def test_the_actions_are_folded(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        row = _json(cli("report", "actor-workload"))["rows"][0]
        assert isinstance(row["by_action"], dict)
        assert sum(row["by_action"].values()) == row["events"]

    def test_more_work_means_more_events(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "DECL-W1")
        first = _json(cli("report", "actor-workload"))["events"]
        _draft(cli, "DECL-W2")
        assert _json(cli("report", "actor-workload"))["events"] > first

    def test_a_window_leaves_out_what_came_before_it(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        later = cli("report", "actor-workload", "--since", "2030-01-01T00:00:00Z")
        assert _json(later)["events"] == 0

    def test_the_actor_is_named(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        row = _json(cli("report", "actor-workload"))["rows"][0]
        assert row["actor"] == "tester"

    def test_the_first_and_last_activity_are_stamped(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        row = _json(cli("report", "actor-workload"))["rows"][0]
        assert row["first_at"] is not None
        assert row["last_at"] is not None


class TestRefusals:
    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "actor-workload", "--limit", "0").code != 0

    def test_an_unparseable_instant_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "actor-workload", "--since", "yesterday").code != 0
