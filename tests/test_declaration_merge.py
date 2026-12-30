"""``declaration merge``: two drafts for one consignment become one."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(
    cli: Callable[..., CliResult],
    number: str,
    *,
    shipment: str = "SHP-1",
    lines: int = 2,
) -> str:
    """A draft declaration on SHP-1 with the lines a merge moves."""
    created = cli("declaration", "create", "--number", number, "--shipment", shipment, "--currency", "EUR")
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
            str(index + 1),
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        assert added.code == 0, added.text
    return number


def _lines(cli: Callable[..., CliResult], number: str) -> list[dict[str, object]]:
    shown = _json(cli("declaration", "show", "--declaration", number))["rows"][0]
    return list(shown["lines"])


def _merge(cli: Callable[..., CliResult], source: str, target: str) -> dict[str, Any]:
    return _json(cli("declaration", "merge", source, "--into", target, "--reason", "one invoice, two files"))


class TestMerge:
    def test_the_lines_move_to_the_surviving_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A", lines=2)
        _draft(cli, "DECL-B", lines=1)
        payload = _merge(cli, "DECL-B", "DECL-A")
        assert payload["kept"] == "DECL-A"
        assert payload["moved_lines"] == 1
        assert len(_lines(cli, "DECL-A")) == 3

    def test_the_emptied_declaration_is_discarded(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        _draft(cli, "DECL-B", lines=1)
        payload = _merge(cli, "DECL-B", "DECL-A")
        assert payload["discarded"] == "DECL-B"
        assert cli("declaration", "show", "--declaration", "DECL-B").code != 0

    def test_the_open_draft_count_drops_by_one(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        _draft(cli, "DECL-B", lines=1)
        before = len(_json(cli("declaration", "list", "--state", "draft"))["rows"])
        _merge(cli, "DECL-B", "DECL-A")
        after = len(_json(cli("declaration", "list", "--state", "draft"))["rows"])
        assert after == before - 1

    def test_the_kept_declaration_keeps_its_own_lines_first(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A", lines=2)
        _draft(cli, "DECL-B", lines=1)
        _merge(cli, "DECL-B", "DECL-A")
        assert [row["description"] for row in _lines(cli, "DECL-A")][:2] == ["Goods 1", "Goods 2"]


class TestRefusals:
    def test_a_declaration_cannot_be_merged_into_itself(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        assert cli("declaration", "merge", "DECL-A", "--into", "DECL-A", "--reason", "x").code != 0

    def test_a_lodged_declaration_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        assert cli("declaration", "merge", "DECL-1", "--into", "DECL-A", "--reason", "x").code != 0

    def test_an_unknown_reference_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-A")
        assert cli("declaration", "merge", "NOPE", "--into", "DECL-A", "--reason", "x").code != 0

    def test_a_merge_needs_a_reason(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "DECL-A")
        _draft(cli, "DECL-B", lines=1)
        assert cli("declaration", "merge", "DECL-B", "--into", "DECL-A").code != 0
