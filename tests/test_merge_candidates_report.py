"""``report merge-candidates``: drafts that look like one consignment split in two."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str, *, lines: int = 1) -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    for index in range(lines):
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            number,
            "--heading",
            "8471.30",
            "--description",
            f"Goods {index + 1}",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        assert added.code == 0, added.text


class TestMergeCandidates:
    def test_one_draft_is_not_a_candidate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A", lines=2)
        assert _json(cli("report", "merge-candidates"))["shipments"] == 0

    def test_two_drafts_on_one_shipment_are(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A", lines=2)
        _draft(cli, "DECL-B")
        payload = _json(cli("report", "merge-candidates"))
        assert payload["shipments"] == 1
        assert payload["drafts"] == 2
        assert payload["spare"] == 1

    def test_the_group_names_the_shipment_and_the_trader(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        _draft(cli, "DECL-B")
        row = _json(cli("report", "merge-candidates"))["rows"][0]
        assert row["shipment"] == "SHP-1"
        assert row["trader"] == "ACME"

    def test_each_draft_carries_its_lines_and_value(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A", lines=2)
        _draft(cli, "DECL-B")
        drafts = _json(cli("report", "merge-candidates"))["rows"][0]["drafts"]
        by_number = {row["declaration"]: row for row in drafts}
        assert by_number["DECL-A"]["lines"] == 2
        assert by_number["DECL-A"]["declared"] == "$200.00"
        assert by_number["DECL-B"]["declared"] == "$100.00"

    def test_the_group_totals_what_was_declared(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A", lines=2)
        _draft(cli, "DECL-B")
        row = _json(cli("report", "merge-candidates"))["rows"][0]
        assert row["declared"] == "$300.00"

    def test_a_lodged_declaration_is_not_a_candidate(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        assert _json(cli("report", "merge-candidates"))["shipments"] == 0

    def test_merging_clears_the_candidate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        _draft(cli, "DECL-B")
        merged = cli("declaration", "merge", "DECL-B", "--into", "DECL-A", "--reason", "one invoice")
        assert merged.code == 0, merged.text
        assert _json(cli("report", "merge-candidates"))["shipments"] == 0

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "merge-candidates", "--limit", "0").code != 0
