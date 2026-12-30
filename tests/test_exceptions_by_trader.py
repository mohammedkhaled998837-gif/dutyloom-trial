"""``report exceptions --by-trader``: whose share of the morning list this is.

The list is worked through one item at a time and most items belong to a trader who is waiting
on the answer. The tests pin the fold, that an item with no trader keeps its own row instead of
disappearing, and that the row names what is wrong rather than how many tickets there are.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.reports import exceptions
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _item(kind: str, reference: str, trader: str | None = "ACME") -> exceptions.Exception_:
    return exceptions.Exception_(kind=kind, reference=reference, detail="something", trader=trader)


class TestByTraderFold:
    def test_one_row_per_trader(self) -> None:
        items = [_item("hold", "D-1"), _item("hold", "D-2"), _item("hold", "D-3", "BETA")]
        rows = exceptions.by_trader(items)
        assert {row.trader for row in rows} == {"ACME", "BETA"}

    def test_the_busiest_queue_leads(self) -> None:
        items = [_item("hold", "D-1"), _item("hold", "D-2"), _item("hold", "D-3", "BETA")]
        rows = exceptions.by_trader(items)
        assert rows[0].trader == "ACME"
        assert rows[0].count == 2

    def test_the_kinds_are_named_once(self) -> None:
        items = [_item("hold", "D-1"), _item("hold", "D-2"), _item("waiver", "D-3")]
        rows = exceptions.by_trader(items)
        assert rows[0].kinds == ("hold", "waiver")

    def test_only_a_few_references_are_carried(self) -> None:
        items = [_item("hold", f"D-{index}") for index in range(9)]
        assert len(exceptions.by_trader(items)[0].references) == 5

    def test_an_item_without_a_trader_keeps_a_row(self) -> None:
        rows = exceptions.by_trader([_item("bond", "BND-1", None)])
        assert rows[0].trader == exceptions.UNATTRIBUTED

    def test_nothing_to_fold_is_no_rows(self) -> None:
        assert exceptions.by_trader([]) == ()


class TestTraderOnTheItem:
    def test_a_held_declaration_names_its_trader(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "x-ray").code == 0
        payload = _json(cli("report", "exceptions"))
        held = [row for row in payload["rows"] if row["kind"] == "declaration_on_hold"]
        assert held[0]["trader"] == "ACME"

    def test_an_expired_bond_names_its_trader(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BND-9",
            "--kind",
            "surety",
            "--limit",
            "5000",
            "--valid-until",
            "2026-01-01T00:00:00Z",
        )
        assert added.code == 0, added.text
        payload = _json(cli("report", "exceptions"))
        expired = [row for row in payload["rows"] if row["kind"] == "bond_expired"]
        assert expired
        assert expired[0]["trader"] == "ACME"


class TestByTraderFlag:
    def test_the_flag_moves_the_rows_to_traders(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "x-ray").code == 0
        payload = _json(cli("report", "exceptions", "--by-trader"))
        assert payload["grouped_by"] == "trader"
        assert payload["rows"][0]["trader"] == "ACME"

    def test_the_default_lists_each_item(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "x-ray").code == 0
        payload = _json(cli("report", "exceptions"))
        assert payload["grouped_by"] == "item"
        assert payload["rows"][0]["kind"] == "declaration_on_hold"

    def test_both_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "exceptions", "--by-kind", "--by-trader").code == 2

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "exceptions"))
        assert isinstance(payload["traders"], list)
