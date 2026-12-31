"""The consignment book: what is at the port with nothing lodged against it."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from dutyloom.reports import shipments
from tests.conftest import CliResult
from tests.desk_day import desk_now


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _shipment(cli: Callable[..., CliResult], reference: str, *, days_ago: int = 0) -> None:
    arrival = (desk_now() - timedelta(days=days_ago)).isoformat()
    added = cli(
        "shipment",
        "add",
        "--reference",
        reference,
        "--trader",
        "ACME",
        "--mode",
        "sea",
        "--port",
        "EGALY",
        "--arrival",
        arrival,
    )
    assert added.code == 0, added.text


class TestShipmentReportCommand:
    def test_the_seeded_shipment_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments"))
        assert payload["count"] == 1
        row = payload["rows"][0]
        assert row["reference"] == "SHP-1"
        assert row["trader"] == "ACME"
        assert row["mode"] == "sea"

    def test_a_declaration_counts_against_its_shipment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments"))
        assert payload["rows"][0]["open_declarations"] == 1

    def test_a_shipment_at_the_port_with_nothing_lodged_is_stuck(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _shipment(cli, "SHP-LATE", days_ago=20)
        payload = _json(cli("report", "shipments", "--stuck-days", "7"))
        stuck = [row["reference"] for row in payload["rows"] if row["stuck"]]
        assert "SHP-LATE" in stuck
        assert payload["stuck"] == len(stuck)

    def test_a_longer_grace_makes_the_same_shipment_fine(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _shipment(cli, "SHP-LATE", days_ago=20)
        payload = _json(cli("report", "shipments", "--stuck-days", "60"))
        stuck = [row["reference"] for row in payload["rows"] if row["stuck"]]
        assert "SHP-LATE" not in stuck

    def test_a_future_arrival_reads_as_zero_days(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _shipment(cli, "SHP-NEXT", days_ago=-10)
        rows = _json(cli("report", "shipments"))["rows"]
        future = [row for row in rows if row["reference"] == "SHP-NEXT"]
        assert future[0]["days_since_arrival"] == 0
        assert future[0]["stuck"] is False

    def test_the_status_filter_keeps_one_status(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        arrived = cli("report", "shipments", "--status", "arrived").payload
        expected = cli("report", "shipments", "--status", "expected").payload
        assert arrived is not None
        assert expected is not None
        assert arrived["count"] == 0
        assert expected["count"] == 1

    def test_an_unknown_status_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "shipments", "--status", "nonsense").code == 2

    def test_stuck_days_has_to_be_positive(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "shipments", "--stuck-days", "0").code == 2

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "shipments", "--trader", "NOPE").code == 2


class TestStuckRule:
    def test_an_arrival_with_nothing_lodged_and_time_passed_is_stuck(self) -> None:
        assert (
            shipments.is_stuck(
                status="arrived",
                days_since_arrival=shipments.STUCK_DAYS,
                open_declarations=0,
                stuck_days=shipments.STUCK_DAYS,
            )
            is True
        )

    def test_a_lodged_shipment_is_never_stuck(self) -> None:
        assert (
            shipments.is_stuck(status="arrived", days_since_arrival=30, open_declarations=1, stuck_days=7)
            is False
        )

    def test_a_cleared_shipment_is_not_stuck(self) -> None:
        assert (
            shipments.is_stuck(status="cleared", days_since_arrival=30, open_declarations=0, stuck_days=7)
            is False
        )

    def test_a_fresh_arrival_is_not_stuck(self) -> None:
        assert (
            shipments.is_stuck(status="arrived", days_since_arrival=1, open_declarations=0, stuck_days=7)
            is False
        )


def _line(port: str, days: int, open_declarations: int, mode: str = "sea") -> shipments.ShipmentLine:
    return shipments.ShipmentLine(
        reference=f"SHP-{port}-{days}-{open_declarations}",
        trader="ACME",
        mode=mode,
        port=port,
        arrival_at=datetime(2026, 3, 1, tzinfo=UTC),
        status="arrived",
        days_since_arrival=days,
        open_declarations=open_declarations,
        stuck=shipments.is_stuck(
            status="arrived", days_since_arrival=days, open_declarations=open_declarations, stuck_days=7
        ),
    )


class TestByPort:
    def test_one_row_per_port(self) -> None:
        rows = shipments.by_port([_line("ALEX", 3, 1), _line("ALEX", 9, 0), _line("PORT SAID", 2, 0)])
        assert {row.port for row in rows} == {"ALEX", "PORT SAID"}
        assert len(rows) == 2

    def test_the_port_with_the_most_stuck_leads(self) -> None:
        rows = shipments.by_port([_line("ALEX", 9, 0), _line("PORT SAID", 10, 0), _line("PORT SAID", 11, 0)])
        assert rows[0].port == "PORT SAID"

    def test_unlodged_counts_consignments_with_nothing_against_them(self) -> None:
        rows = shipments.by_port([_line("ALEX", 3, 0), _line("ALEX", 3, 2)])
        assert rows[0].unlodged == 1

    def test_the_oldest_arrival_is_carried(self) -> None:
        rows = shipments.by_port([_line("ALEX", 3, 1), _line("ALEX", 12, 1)])
        assert rows[0].oldest_days == 12

    def test_the_modes_are_collected(self) -> None:
        rows = shipments.by_port([_line("ALEX", 3, 1, "sea"), _line("ALEX", 3, 1, "air")])
        assert rows[0].modes == ("air", "sea")

    def test_nothing_to_fold_is_no_rows(self) -> None:
        assert shipments.by_port([]) == ()


class TestByPortCommand:
    def test_the_flag_moves_the_rows_to_ports(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments", "--by-port"))
        assert payload["grouped_by"] == "port"
        row = payload["rows"][0]
        assert row["port"] == "ALEX"
        assert row["count"] == 1

    def test_the_default_stays_one_row_per_consignment(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments"))
        assert payload["grouped_by"] == "shipment"
        assert payload["rows"][0]["reference"] == "SHP-1"

    def test_the_ports_array_is_there_either_way(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments"))
        ports = payload["ports"]
        assert isinstance(ports, list)
        assert ports[0]["port"] == "ALEX"


class TestByMode:
    def test_one_row_per_mode(self) -> None:
        rows = shipments.by_mode([_line("ALEX", 3, 1, "sea"), _line("ALEX", 4, 1, "air")])
        assert {row.mode for row in rows} == {"air", "sea"}

    def test_the_mode_with_the_most_stuck_leads(self) -> None:
        rows = shipments.by_mode(
            [_line("ALEX", 9, 0, "air"), _line("ALEX", 10, 0, "sea"), _line("ALEX", 11, 0, "sea")]
        )
        assert rows[0].mode == "sea"

    def test_the_same_stuck_rule_applies(self) -> None:
        rows = shipments.by_mode([_line("ALEX", 6, 0, "air")])
        assert rows[0].stuck == 0
        assert rows[0].unlodged == 1

    def test_nothing_to_fold_is_no_rows(self) -> None:
        assert shipments.by_mode([]) == ()


class TestModeCommand:
    def test_the_flag_moves_the_rows_to_modes(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments", "--by-mode"))
        assert payload["grouped_by"] == "mode"
        assert payload["rows"][0]["mode"] == "sea"

    def test_both_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "shipments", "--by-port", "--by-mode").code == 2

    def test_the_modes_array_is_there_either_way(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments"))
        modes = payload["modes"]
        assert isinstance(modes, list)
        assert modes[0]["mode"] == "sea"


class TestByTraderFold:
    def test_one_row_per_trader(self) -> None:
        rows = shipments.by_trader([_line("ALEX", 3, 1), _line("ALEX", 4, 1)])
        assert len(rows) == 1
        assert rows[0].trader == "ACME"

    def test_the_trader_waiting_longest_leads(self) -> None:
        first = _line("ALEX", 3, 1)
        second = shipments.ShipmentLine(
            reference="SHP-2",
            trader="BETA",
            mode="sea",
            port="ALEX",
            arrival_at=datetime(2026, 3, 1, tzinfo=UTC),
            status="arrived",
            days_since_arrival=30,
            open_declarations=0,
            stuck=True,
        )
        rows = shipments.by_trader([first, second])
        assert rows[0].trader == "BETA"

    def test_stuck_and_unlodged_are_counted(self) -> None:
        rows = shipments.by_trader([_line("ALEX", 9, 0), _line("ALEX", 2, 1)])
        assert rows[0].stuck == 1
        assert rows[0].unlodged == 1

    def test_nothing_to_fold_is_no_rows(self) -> None:
        assert shipments.by_trader([]) == ()


class TestByTraderFlag:
    def test_the_flag_moves_the_rows_to_traders(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments", "--by-trader"))
        assert payload["grouped_by"] == "trader"
        assert payload["rows"][0]["trader"] == "ACME"

    def test_three_groupings_at_once_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "shipments", "--by-port", "--by-trader").code == 2

    def test_the_traders_array_is_there_either_way(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "shipments"))
        assert isinstance(payload["traders"], list)
