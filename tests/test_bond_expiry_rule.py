"""Whether a facility has run out is one rule, asked as an instant and as a day.

The exceptions report compared the stored instant to now, the bonds report compared the desk's
day, and the deadlines report compared a UTC date to today - three answers to one question, and
two of them on the wrong calendar.
"""

from __future__ import annotations

from datetime import date, datetime

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.spec.billing import Bond
from dutyloom.spec.enums import BondKind, BondState


def _bond(state: BondState, valid_until: datetime) -> Bond:
    return Bond(
        id="bnd-1",
        trader_id="trd-1",
        reference="BND-1",
        kind=BondKind.SURETY,
        state=state,
        limit=Money(50000_00),
        used=Money(0),
        valid_until=valid_until,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


class TestTheInstant:
    def test_an_active_facility_inside_its_term_is_not_expired(self) -> None:
        bond = _bond(BondState.ACTIVE, datetime(2026, 3, 20, tzinfo=UTC))
        assert not bond.expired_at(datetime(2026, 3, 19, tzinfo=UTC))

    def test_it_is_expired_after_the_term(self) -> None:
        bond = _bond(BondState.ACTIVE, datetime(2026, 3, 20, tzinfo=UTC))
        assert bond.expired_at(datetime(2026, 3, 21, tzinfo=UTC))

    def test_the_moment_it_ends_is_still_inside(self) -> None:
        bond = _bond(BondState.ACTIVE, datetime(2026, 3, 20, tzinfo=UTC))
        assert not bond.expired_at(datetime(2026, 3, 20, tzinfo=UTC))

    def test_a_closed_out_facility_is_expired(self) -> None:
        bond = _bond(BondState.EXPIRED, datetime(2026, 3, 20, tzinfo=UTC))
        assert bond.expired_at(datetime(2026, 1, 2, tzinfo=UTC))


class TestTheDay:
    def test_the_last_day_of_the_term_is_not_expired(self) -> None:
        bond = _bond(BondState.ACTIVE, datetime(2026, 3, 20, tzinfo=UTC))
        assert not bond.expired_on(date(2026, 3, 20))

    def test_the_day_after_is(self) -> None:
        bond = _bond(BondState.ACTIVE, datetime(2026, 3, 20, tzinfo=UTC))
        assert bond.expired_on(date(2026, 3, 21))

    def test_a_cairo_reading_sees_the_day_it_lands_on(self) -> None:
        """23:00 in Cairo on the 20th is 21:00 UTC the same day, so the day is the 20th."""
        from zoneinfo import ZoneInfo

        cairo = ZoneInfo("Africa/Cairo")
        bond = _bond(BondState.ACTIVE, datetime(2026, 3, 20, 21, 0, tzinfo=UTC))
        assert not bond.expired_on(date(2026, 3, 20), cairo)
        assert bond.expired_on(date(2026, 3, 21), cairo)
