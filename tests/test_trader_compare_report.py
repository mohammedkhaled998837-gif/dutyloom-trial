"""``report trader-compare``: two traders side by side."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _second_trader(cli: Callable[..., CliResult], code: str = "BOREAL") -> None:
    added = cli("trader", "add", "--code", code, "--name", "Boreal Imports")
    assert added.code == 0, added.text


class TestComparison:
    def test_both_sides_are_read(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _second_trader(cli)
        payload = _json(cli("report", "trader-compare", "--left", "ACME", "--right", "BOREAL"))
        assert payload["left"]["trader"] == "ACME"
        assert payload["right"]["trader"] == "BOREAL"

    def test_the_lodged_work_is_counted(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _second_trader(cli)
        payload = _json(cli("report", "trader-compare", "--left", "ACME", "--right", "BOREAL"))
        assert payload["left"]["lodged"] == 1
        assert payload["right"]["lodged"] == 0

    def test_a_trader_with_no_work_is_still_shown(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _second_trader(cli)
        payload = _json(cli("report", "trader-compare", "--left", "ACME", "--right", "BOREAL"))
        assert payload["right"]["declared"] == "$0.00"

    def test_the_differences_are_ordered_by_size(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _second_trader(cli)
        payload = _json(cli("report", "trader-compare", "--left", "ACME", "--right", "BOREAL"))
        rows = payload["differences"]
        sizes = [abs(row["difference_cents"]) for row in rows]
        assert sizes == sorted(sizes, reverse=True)

    def test_the_collection_ratio_is_reported(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _second_trader(cli)
        payload = _json(cli("report", "trader-compare", "--left", "ACME", "--right", "BOREAL"))
        assert payload["left"]["collection_ratio_bp"] == 0  # nothing paid yet
        assert payload["right"]["collection_ratio_bp"] == 0

    def test_the_same_trader_twice_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "trader-compare", "--left", "ACME", "--right", "acme").code != 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "trader-compare", "--left", "ACME", "--right", "NOPE").code != 0

    def test_the_ceiling_is_shown_when_one_is_set(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _second_trader(cli)
        set_limit = cli("trader", "credit-limit", "ACME", "--limit", "5000")
        assert set_limit.code == 0, set_limit.text
        payload = _json(cli("report", "trader-compare", "--left", "ACME", "--right", "BOREAL"))
        assert payload["left"]["ceiling"] == "$5,000.00"
        assert payload["right"]["ceiling"] is None
