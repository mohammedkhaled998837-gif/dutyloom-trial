"""``report cycle-time``: how long a file waits, and whose wait it was."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-C") -> None:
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


class TestStages:
    def test_an_empty_book_measures_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "cycle-time"))
        assert payload["draft_to_lodged"]["count"] == 0
        assert payload["end_to_end"]["count"] == 0

    def test_a_draft_is_counted_as_waiting_now(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("report", "cycle-time"))
        stage = payload["draft_to_lodged"]
        assert stage["count"] == 1
        assert stage["open_now"] == 1

    def test_a_lodged_file_is_finished_in_the_first_stage(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "cycle-time"))
        stage = payload["draft_to_lodged"]
        assert stage["count"] == 1
        assert stage["open_now"] == 0

    def test_a_released_file_measures_both_stages(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "889.83",
            "--method",
            "transfer",
            "--reference",
            "TRX-C",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
        )
        assert paid.code == 0, paid.text
        released = cli("declaration", "release", "--declaration", "DECL-1")
        assert released.code == 0, released.text
        payload = _json(cli("report", "cycle-time"))
        assert payload["lodged_to_released"]["count"] == 1
        assert payload["end_to_end"]["count"] == 1

    def test_a_voided_file_is_left_out(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        voided = cli("declaration", "void", "--declaration", "DECL-C", "--reason", "cancelled")
        assert voided.code == 0, voided.text
        assert _json(cli("report", "cycle-time"))["draft_to_lodged"]["count"] == 0


class TestRows:
    def test_the_slowest_file_is_named(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "cycle-time"))
        assert payload["slowest"][0]["declaration"] == "DECL-1"

    def test_a_draft_is_not_named_because_it_has_not_started_waiting(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _json(cli("report", "cycle-time"))["slowest"] == []

    def test_the_trader_filter_narrows_the_measure(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "cycle-time", "--trader", "ACME"))
        assert payload["draft_to_lodged"]["count"] == 1
        other = cli("report", "cycle-time", "--trader", "NOPE")
        assert other.code != 0


class TestRefusals:
    def test_there_is_no_limit_to_time_a_page_with(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        # The stages are timed over every declaration in the window. A --limit here would time
        # a page and report it as the book's speed, so the option is refused rather than obeyed.
        assert cli("report", "cycle-time", "--limit", "0").code != 0
        assert cli("report", "cycle-time", "--limit", "100").code != 0

    def test_an_unparseable_instant_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "cycle-time", "--since", "yesterday").code != 0


class TestByTrader:
    def test_the_traders_files_are_folded_together(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "cycle-time", "--by-trader"))
        assert payload["count"] == 1
        row = payload["traders"][0]
        assert row["trader"] == "ACME"
        assert row["files"] == 1

    def test_the_trader_view_still_names_the_slowest_file(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "cycle-time", "--by-trader"))
        assert payload["slowest"][0]["declaration"] == "DECL-1"

    def test_a_trader_with_a_draft_has_a_draft_median(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("report", "cycle-time", "--by-trader"))
        row = payload["traders"][0]
        assert row["trader"] == "ACME"
        assert row["draft_median_days"] == 0

    def test_the_stage_view_is_not_in_the_trader_view(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "cycle-time", "--by-trader"))
        assert "draft_to_lodged" not in payload
