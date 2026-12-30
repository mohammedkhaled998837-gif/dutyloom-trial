"""Days from lodgement to release, and the month-by-month shape behind them."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.reports import clearance
from dutyloom.spec.declarations import DeclarationDraft
from dutyloom.spec.enums import DeclarationState
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _clear(cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        lodged["total"].lstrip("$"),
        "--method",
        "transfer",
        "--received-at",
        "2026-03-05T10:00:00Z",
    )
    assert paid.code == 0, paid.text
    assert cli("declaration", "release", "--declaration", "DECL-1").code == 0


class TestMedianOf:
    def test_no_values_is_zero(self) -> None:
        assert clearance.median_of([]) == 0

    def test_an_odd_count_takes_the_middle(self) -> None:
        assert clearance.median_of([9, 1, 5]) == 5

    def test_an_even_count_averages_the_middle_two(self) -> None:
        assert clearance.median_of([1, 2, 100, 101]) == 51

    def test_the_input_order_does_not_matter(self) -> None:
        assert clearance.median_of([7, 3, 5]) == clearance.median_of([5, 3, 7])


class TestMonthKey:
    def test_a_single_digit_month_is_padded(self) -> None:
        from datetime import datetime

        from dutyloom.clock import UTC

        assert clearance.month_key(datetime(2026, 3, 9, tzinfo=UTC)) == "2026-03"


class TestClearanceCommand:
    def test_nothing_released_reads_empty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "clearance"))
        assert payload["count"] == 0
        assert payload["median_days"] == 0
        assert payload["mean_days"] == 0.0
        assert payload["slowest"] == []
        assert payload["months"] == []

    def test_a_lodged_but_unreleased_declaration_is_not_timed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _json(cli("report", "clearance"))["count"] == 0

    def test_a_released_declaration_appears(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _clear(cli, lodged)
        payload = _json(cli("report", "clearance"))
        row = payload["slowest"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["days"] >= 0
        assert payload["count"] == 1
        assert len(payload["months"]) == 1

    def test_the_trader_filter_keeps_the_holders(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _clear(cli, lodged)
        assert _json(cli("report", "clearance", "--trader", "ACME"))["count"] == 1

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "clearance", "--trader", "OTHER").code == 2

    def test_slowest_has_to_be_positive(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("report", "clearance", "--slowest", "0").code == 2


class TestClearanceTiming:
    def test_the_days_come_from_the_two_recorded_instants(self, lodged: dict[str, str], repos: Repos) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id,
            DeclarationState.RELEASED,
            lodged_at="2026-03-01T09:00:00+00:00",
            released_at="2026-03-09T09:00:00+00:00",
        )
        report = clearance.build(repos)
        assert report.count == 1
        assert report.lines[0].days == 8
        assert report.median_days == 8

    def test_a_release_without_a_lodgement_is_left_out(self, lodged: dict[str, str], repos: Repos) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        never_lodged = repos.declarations.create(
            DeclarationDraft(
                number="DECL-2",
                shipment_id=declaration.shipment_id,
                trader_id=declaration.trader_id,
                currency="EUR",
                fx_rate_micro=1_100_000,
            )
        )
        repos.declarations.update_state(
            never_lodged.id,
            DeclarationState.RELEASED,
            released_at="2026-03-09T09:00:00+00:00",
        )
        assert repos.declarations.get(never_lodged.id).lodged_at is None
        assert clearance.build(repos).count == 0

    def test_the_slowest_clearance_comes_first(self, lodged: dict[str, str], repos: Repos) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id,
            DeclarationState.RELEASED,
            lodged_at="2026-02-01T09:00:00+00:00",
            released_at="2026-02-03T09:00:00+00:00",
        )
        second = repos.declarations.create(
            DeclarationDraft(
                number="DECL-2",
                shipment_id=declaration.shipment_id,
                trader_id=declaration.trader_id,
                currency="EUR",
                fx_rate_micro=1_100_000,
            )
        )
        repos.declarations.update_state(
            second.id,
            DeclarationState.RELEASED,
            lodged_at="2026-03-01T09:00:00+00:00",
            released_at="2026-03-20T09:00:00+00:00",
        )
        report = clearance.build(repos)
        assert report.count == 2
        assert [line.declaration for line in report.lines] == ["DECL-2", "DECL-1"]
        assert report.median_days == (2 + 19) // 2
        assert [bucket.month for bucket in report.months] == ["2026-02", "2026-03"]
        assert report.months[1].slowest_days == 19

    def test_slowest_limits_the_lines_but_not_the_months(self, lodged: dict[str, str], repos: Repos) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id,
            DeclarationState.RELEASED,
            lodged_at="2026-03-01T09:00:00+00:00",
            released_at="2026-03-04T09:00:00+00:00",
        )
        report = clearance.build(repos, slowest=0)
        assert report.count == 1
        assert report.months[0].count == 1


@pytest.mark.parametrize("slowest", [1, 5])
def test_the_default_limit_is_a_whole_number(slowest: int) -> None:
    assert slowest <= clearance.SLOWEST_LIMIT


def _line(days: int, port: str | None = "ALEX") -> clearance.ClearanceLine:
    return clearance.ClearanceLine(
        declaration=f"DECL-{days}-{port}",
        trader="ACME",
        lodged_at=datetime(2026, 3, 1, tzinfo=UTC),
        released_at=datetime(2026, 3, 1, tzinfo=UTC),
        days=days,
        port=port,
    )


class TestByPort:
    def test_one_row_per_port(self) -> None:
        rows = clearance.by_port([_line(2), _line(5, "PORT SAID")])
        assert {row.port for row in rows} == {"ALEX", "PORT SAID"}

    def test_the_slowest_median_leads(self) -> None:
        rows = clearance.by_port([_line(2), _line(3, "PORT SAID"), _line(9, "PORT SAID")])
        assert rows[0].port == "PORT SAID"

    def test_a_declaration_without_a_port_keeps_a_row(self) -> None:
        rows = clearance.by_port([_line(4, None)])
        assert rows[0].port == clearance.UNKNOWN_PORT

    def test_the_mean_and_the_worst_are_carried(self) -> None:
        rows = clearance.by_port([_line(2), _line(4)])
        assert rows[0].mean_days == 3.0
        assert rows[0].slowest_days == 4

    def test_nothing_cleared_folds_to_nothing(self) -> None:
        assert clearance.by_port([]) == ()


class TestByPortFlag:
    def test_the_flag_moves_the_rows_to_ports(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _clear(cli, lodged)
        payload = _json(cli("report", "clearance", "--by-port"))
        assert payload["grouped_by"] == "port"
        assert payload["rows"][0]["port"] == "ALEX"

    def test_the_default_lists_each_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _clear(cli, lodged)
        payload = _json(cli("report", "clearance"))
        assert payload["grouped_by"] == "declaration"
        assert payload["slowest"][0]["declaration"] == "DECL-1"

    def test_the_ports_array_is_there_either_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _clear(cli, lodged)
        payload = _json(cli("report", "clearance"))
        assert isinstance(payload["ports"], list)
