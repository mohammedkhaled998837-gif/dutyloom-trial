"""Ages across midnight on the desk calendar, including while UTC is still yesterday."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories

CAIRO = ZoneInfo("Africa/Cairo")
EVENING = datetime(2026, 3, 2, 22, tzinfo=CAIRO)
Cli = Callable[..., CliResult]


@pytest.fixture(autouse=True)
def evening(clock: FixedClock, monkeypatch: pytest.MonkeyPatch) -> None:
    clock.set(EVENING)
    monkeypatch.setenv("DUTYLOOM_TZ", CAIRO.key)
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())


@pytest.fixture(params=[8, 0], ids=["08am", "midnight"])
def tomorrow(
    request: pytest.FixtureRequest, clock: FixedClock, monkeypatch: pytest.MonkeyPatch
) -> Callable[[], None]:
    # March 2 at 22:00 to March 3 at 08:00 or 00:00 crosses one Cairo midnight.
    # At 00:00 both instants are March 2 in UTC, so a UTC default would give zero.
    def advance() -> None:
        clock.set(datetime(2026, 3, 3, request.param, tzinfo=CAIRO))
        monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())

    return advance


def report(cli: Cli, *args: str) -> dict[str, Any]:
    result = cli("report", *args)
    assert result.code == 0, result.text
    return result.payload


def test_interest_includes_the_last_desk_day(
    cli: Cli, make: Factories, clock: FixedClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock.set(datetime(2026, 3, 30, 22, tzinfo=CAIRO))
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())
    assert cli("config", "set-late-interest", "--rate", "12%", "--grace-days", "0").code == 0
    make.lodged(unit_price="10000")
    clock.set(datetime(2026, 3, 31, 8, tzinfo=CAIRO))
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())
    # March 30 to 31 is one day. 88,000 cents at 12% for 1/365 year floors to 28 cents.
    row = report(cli, "interest", "--month", "2026-03")["rows"][0]
    assert row["outstanding"] == "$880.00"
    assert row["interest_in_month"] == row["interest_to_date"] == "$0.28"


def test_clearance_groups_by_the_same_calendar_as_its_wait(
    cli: Cli, make: Factories, clock: FixedClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock.set(datetime(2026, 4, 1, 0, 30, tzinfo=CAIRO))
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())
    number = make.paid()
    clock.set(datetime(2026, 4, 1, 8, tzinfo=CAIRO))
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())
    assert cli("declaration", "release", "--declaration", number).code == 0
    # Both events are on April 1, zero days apart, even though UTC lodgement is in March.
    bucket = report(cli, "clearance")["months"][0]
    assert (bucket["month"], bucket["median_days"]) == ("2026-04", 0)


def test_aging_and_pipeline(cli: Cli, lodged: dict[str, str], tomorrow: Callable[[], None]) -> None:
    tomorrow()
    # Lodged and assessed March 2, read March 3, so both ages reach the one-day threshold.
    assert report(cli, "aging", "--min-days", "1")["rows"][0]["age_days"] == 1
    assert report(cli, "aging", "--min-days", "2")["rows"] == []
    pipeline = report(cli, "pipeline", "--stuck-days", "1")
    assert pipeline["stuck"][0]["idle_days"] == 1
    assert max(stage["oldest_days"] for stage in pipeline["stages"]) == 1
    assert pipeline["traders"][0]["oldest_days"] == 1
    assert pipeline["traders"][0]["stuck"] == 1


def test_credit_and_fx(cli: Cli, make: Factories, tomorrow: Callable[[], None]) -> None:
    make.payment()
    assert (
        cli(
            "fx", "record", "--currency", "EUR", "--rate", "1.20", "--effective-from", EVENING.isoformat()
        ).code
        == 0
    )
    tomorrow()
    # Both the receipt and the rate took effect on the 2nd, one date before the 3rd.
    assert report(cli, "credit", "--min-days", "1")["rows"][0]["oldest_days"] == 1
    assert report(cli, "fx")["rows"][0]["age_days"] == 1


def test_disputes(cli: Cli, make: Factories, tomorrow: Callable[[], None]) -> None:
    dispute = make.dispute(make.lodged())
    tomorrow()
    # Opened on the 2nd and settled on the 3rd, one day in either state.
    assert report(cli, "disputes")["rows"][0]["age_days"] == 1
    assert cli("dispute", "settle", "--dispute", dispute, "--resolution", "upheld").code == 0
    assert report(cli, "dispute-outcomes")["rows"][0]["mean_days"] == 1


def test_holds_inspections_and_exceptions(cli: Cli, make: Factories, tomorrow: Callable[[], None]) -> None:
    number = make.lodged()
    assert cli("declaration", "hold", "--declaration", number, "--reason", "x-ray").code == 0
    tomorrow()
    # Hold started March 2 and cleared March 3, one day in all three views.
    assert report(cli, "holds")["rows"][0]["age_days"] == 1
    assert report(cli, "inspections")["rows"][0]["days"] == 1
    held = [r for r in report(cli, "exceptions")["rows"] if r["kind"] == "declaration_on_hold"]
    assert held[0]["detail"] == "held 1 day(s): x-ray"
    assert cli("declaration", "clear", "--declaration", number).code == 0
    closed = report(cli, "inspections")
    assert closed["open_now"] == 0
    assert closed["median_days"] == 1


def test_refunds_and_exceptions(
    cli: Cli, make: Factories, lodged: dict[str, str], tomorrow: Callable[[], None]
) -> None:
    make.payment(amount=lodged["total"].lstrip("$"), allocate=True)
    number = lodged["declaration"]
    assert cli("declaration", "amend", "--declaration", number, "--reason", "correction").code == 0
    assert cli("declaration", "set-costs", "--declaration", number, "--freight", "10").code == 0
    assert cli("declaration", "lodge", "--declaration", number).code == 0
    assert cli("declaration", "assess", "--declaration", number).code == 0
    make.refund_claim(lodged["assessment_id"])
    tomorrow()
    # Claim opened March 2 and still open March 3, one day in both queues.
    assert report(cli, "refunds")["open_claims"][0]["age_days"] == 1
    claims = [r for r in report(cli, "exceptions")["rows"] if r["kind"] == "refund_open"]
    assert "for 1 day(s)" in claims[0]["detail"]


def test_voids(cli: Cli, make: Factories, tomorrow: Callable[[], None]) -> None:
    assert cli("declaration", "void", "--declaration", make.lodged(), "--reason", "duplicate").code == 0
    tomorrow()
    # Voided March 2, one day before March 3. No duty survives the void.
    assert report(cli, "voids")["voids"][0]["days_ago"] == 1
    assert report(cli, "aging")["total_outstanding"] == "$0.00"


def test_shipment_wait(cli: Cli, make: Factories, tomorrow: Callable[[], None]) -> None:
    shipment = make.shipment(arrival=EVENING.isoformat())
    assert cli("shipment", "arrive", shipment).code == 0
    tomorrow()
    # Arrived March 2 with no declaration by March 3, exactly one desk day waiting.
    rows = report(cli, "shipments", "--stuck-days", "1")["rows"]
    row = next(line for line in rows if line["reference"] == shipment)
    assert row["days_since_arrival"] == 1
    assert row["stuck"] is True
    assert report(cli, "dwell")["longest_wait"] == 1


def test_clearance_dwell_and_punctuality(cli: Cli, make: Factories, tomorrow: Callable[[], None]) -> None:
    shipment = make.shipment(arrival=EVENING.isoformat())
    assert cli("shipment", "arrive", shipment).code == 0
    number = make.lodged(shipment=shipment)
    total = report(cli, "aging")["rows"][0]["total"]
    tomorrow()
    make.payment(amount=total.lstrip("$"), allocate=True)
    assert cli("declaration", "release", "--declaration", number).code == 0
    # Arrival, lodgement and assessment were March 2. Payment and release were March 3.
    # Each completed interval therefore spans exactly one desk day.
    cycle = report(cli, "cycle-time")
    assert cycle["end_to_end"]["median_days"] == 1
    assert cycle["slowest"][0]["waiting_days"] == 1
    assert cycle["traders"][0]["release_median_days"] == 1
    assert report(cli, "clearance")["median_days"] == 1
    assert report(cli, "dwell")["average_cleared_days"] == 1
    assert report(cli, "punctuality")["mean_days"] == 1
