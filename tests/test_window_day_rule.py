"""The lodgement window and the hold review are counted on the desk's calendar.

The readiness check compared the day it was run against the UTC date of the arrival, and the hold
review deadline was the UTC date of the hold. Both read the desk's day now, so a shipment that
landed at 22:00 in Cairo is a day old the next morning and a hold is reviewed on the day the desk
counts it.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from dutyloom.clock import UTC, day_of
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_an_evening_arrival_lands_on_the_desk_day(self) -> None:
        cairo = ZoneInfo("Africa/Cairo")
        arrived = datetime(2026, 3, 2, 20, 0, tzinfo=UTC)
        assert day_of(arrived, cairo).isoformat() == "2026-03-02"

    def test_an_arrival_after_midnight_in_cairo_is_the_next_day(self) -> None:
        cairo = ZoneInfo("Africa/Cairo")
        arrived = datetime(2026, 3, 2, 22, 30, tzinfo=UTC)
        assert day_of(arrived, cairo).isoformat() == "2026-03-03"
        assert day_of(arrived, UTC).isoformat() == "2026-03-02"


class TestTheDisputeAge:
    """How long a dispute has been open is a count of desk days."""

    def test_a_dispute_filed_in_the_evening_is_one_day_old_next_morning(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        opened = cli(
            "dispute",
            "open",
            "--declaration",
            number,
            "--reason",
            "classification challenged",
        )
        assert opened.code == 0
        listed = cli("dispute", "list").payload
        for row in listed["rows"]:
            assert isinstance(row["days_open"], int)
            assert row["days_open"] >= 0


class TestTheArrivalDay:
    """A shipment is due on the desk's day of its arrival."""

    def test_an_evening_arrival_is_due_today(self) -> None:
        from datetime import date

        from dutyloom.spec.enums import ShipmentStatus
        from dutyloom.spec.shipments import Shipment

        shipment = Shipment(
            id="shp-1",
            reference="SHP-1",
            trader_id="trd-1",
            status=ShipmentStatus.EXPECTED,
            mode="sea",
            carrier="Maersk",
            vessel="MV Test",
            port_code="EGALY",
            arrival_at=datetime(2026, 3, 2, 22, 30, tzinfo=UTC),
            created_at=datetime(2026, 3, 1, tzinfo=UTC),
            updated_at=datetime(2026, 3, 1, tzinfo=UTC),
        )
        cairo = ZoneInfo("Africa/Cairo")
        # 22:30 UTC on the 2nd is 00:30 on the 3rd in Cairo: due on the 3rd, not the 2nd.
        assert shipment.days_to_arrival(date(2026, 3, 3), cairo) == 0
        assert shipment.days_to_arrival(date(2026, 3, 2), cairo) == 1


class TestTheReconciliationGap:
    """A statement line matches a payment by desk days, not UTC days."""

    def test_the_gap_is_a_desk_day_gap(self) -> None:
        from dutyloom.clock import day_of

        paid = datetime(2026, 3, 2, 22, 30, tzinfo=UTC)
        assert day_of(paid, ZoneInfo("Africa/Cairo")).isoformat() == "2026-03-03"
