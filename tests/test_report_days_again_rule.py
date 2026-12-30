"""The aging sheet, the dormancy list and the forecast read the desk's day.

The aging sheet charged interest from the UTC day a declaration was lodged, the dormancy list
counted quiet days between two UTC dates, and the forecast started its week on the UTC day of the
moment it ran. All three ask `clock` now.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from dutyloom.clock import UTC, day_of, elapsed_days
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_a_quiet_spell_is_counted_in_desk_days(self) -> None:
        cairo = ZoneInfo("Africa/Cairo")
        last = datetime(2026, 3, 2, 20, 0, tzinfo=UTC)
        now = datetime(2026, 3, 3, 6, 0, tzinfo=UTC)
        assert elapsed_days(last, now, cairo) == 1

    def test_the_forecast_week_starts_on_the_desk_day(self) -> None:
        cairo = ZoneInfo("Africa/Cairo")
        moment = datetime(2026, 3, 2, 22, 30, tzinfo=UTC)
        assert day_of(moment, cairo).isoformat() == "2026-03-03"
        assert day_of(moment, UTC).isoformat() == "2026-03-02"


class TestEveryReport:
    def test_the_aging_sheet_runs(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("report", "aging").code == 0

    def test_the_dormancy_list_runs(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "dormant-traders").code == 0

    def test_the_forecast_runs(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("report", "forecast").code == 0


class TestTheHoldAndTheCredit:
    """A hold's review deadline and a held payment's age are desk days."""

    def test_a_hold_placed_in_the_evening_is_reviewed_on_the_desk_day(self) -> None:
        from datetime import timedelta

        cairo = ZoneInfo("Africa/Cairo")
        held = datetime(2026, 3, 2, 20, 0, tzinfo=UTC)
        review_by = day_of(held, cairo) + timedelta(days=3)
        assert review_by.isoformat() == "2026-03-05"

    def test_the_holds_report_runs(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("report", "holds").code == 0

    def test_the_unapplied_report_runs(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.payment(amount="25.00")
        assert cli("report", "unapplied").code == 0

    def test_the_waivers_report_runs(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("report", "waivers").code == 0


class TestTheDrawbackWindow:
    """A drawback window closes on a desk day, and interest runs in desk days."""

    def test_the_window_closes_on_the_desk_day(self) -> None:
        from dutyloom.reports.drawback import days_left_for

        class _Claim:
            window_end = datetime(2026, 3, 20, 22, 30, tzinfo=UTC)

        cairo = ZoneInfo("Africa/Cairo")
        now = datetime(2026, 3, 18, 9, 0, tzinfo=UTC)
        assert days_left_for(_Claim(), now, cairo) == 3
        assert days_left_for(_Claim(), now, UTC) == 2

    def test_the_interest_report_runs(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("report", "interest", "--month", "2026-03").code in {0, 2}


class TestTheAuditDay:
    """The trail is folded into desk days, not UTC days."""

    def test_an_evening_event_lands_on_the_desk_day(self) -> None:
        from dutyloom.reports.audit_summary import by_day
        from dutyloom.spec.audit import AuditEvent

        event = AuditEvent(
            id="aud-1",
            at=datetime(2026, 3, 2, 22, 30, tzinfo=UTC),
            actor="tester",
            action="declaration.lodge",
            entity="declaration",
            entity_id="dcl-1",
            payload={},
        )
        cairo = ZoneInfo("Africa/Cairo")
        assert by_day([event], cairo)[0].day.isoformat() == "2026-03-03"
        assert by_day([event], UTC)[0].day.isoformat() == "2026-03-02"


class TestTheArrivalDate:
    """The day a shipment arrived is the day the desk wrote it down on."""

    def test_the_queue_and_the_closeout_agree(self) -> None:
        """Both read the arrival through `day_of`, so they cannot print different days."""
        from pathlib import Path

        for name in ("lodgement_queue", "shipment_closeout"):
            source = (
                Path(__file__).resolve().parents[1] / "src" / "dutyloom" / "reports" / f"{name}.py"
            ).read_text()
            assert "day_of(shipment.arrival_at" in source
            assert "shipment.arrival_at.date()" not in source

    def test_the_readiness_detail_reads_it_the_same_way(self) -> None:
        from pathlib import Path

        source = (
            Path(__file__).resolve().parents[1] / "src" / "dutyloom" / "domain" / "declaration_guards.py"
        ).read_text()
        assert "day_of(shipment.arrival_at" in source
