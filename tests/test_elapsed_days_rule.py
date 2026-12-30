"""A wait is counted in whole desk days, one rule for every report that measures one.

The cycle-time report and the dispute outcomes each wrote "whole days between two instants, never
negative", both on the UTC calendar. `clock.elapsed_days` holds the rule now.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from dutyloom.clock import UTC, elapsed_days


class TestTheRule:
    def test_a_morning_to_next_morning_is_one_day(self) -> None:
        start = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)
        end = datetime(2026, 3, 3, 8, 0, tzinfo=UTC)
        assert elapsed_days(start, end) == 1

    def test_the_same_day_is_no_days(self) -> None:
        start = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)
        end = datetime(2026, 3, 2, 20, 0, tzinfo=UTC)
        assert elapsed_days(start, end) == 0

    def test_a_clock_that_moved_backwards_is_no_days(self) -> None:
        start = datetime(2026, 3, 5, 8, 0, tzinfo=UTC)
        end = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)
        assert elapsed_days(start, end) == 0

    def test_an_evening_in_cairo_to_the_next_morning_is_one_day(self) -> None:
        """22:00 in Cairo on the 2nd to 08:00 on the 3rd is one day's work, not none."""
        cairo = ZoneInfo("Africa/Cairo")
        start = datetime(2026, 3, 2, 20, 0, tzinfo=UTC)
        end = datetime(2026, 3, 3, 6, 0, tzinfo=UTC)
        assert elapsed_days(start, end, cairo) == 1
        assert elapsed_days(start, end, UTC) == 1

    def test_an_early_morning_start_counts_the_cairo_day(self) -> None:
        """00:30 in Cairo on the 3rd is still the 2nd in UTC, and the wait is measured on the desk."""
        cairo = ZoneInfo("Africa/Cairo")
        start = datetime(2026, 3, 2, 22, 30, tzinfo=UTC)
        end = datetime(2026, 3, 3, 20, 0, tzinfo=UTC)
        assert elapsed_days(start, end, cairo) == 0


class TestTheDomainAdopters:
    """The aging of a declaration and a drawback window are desk days too."""

    def test_a_declaration_lodged_tonight_is_no_days_old_tomorrow_morning(self) -> None:
        from dutyloom.domain.declarations import age_in_days
        from dutyloom.money import Money
        from dutyloom.spec.declarations import Declaration
        from dutyloom.spec.enums import DeclarationState

        declaration = Declaration(
            id="dcl-1",
            number="DECL-1",
            shipment_id="shp-1",
            trader_id="trd-1",
            state=DeclarationState.LODGED,
            currency="EUR",
            fx_rate_micro=1_100_000,
            freight=Money(0),
            insurance=Money(0),
            other_costs=Money(0),
            lodged_at=datetime(2026, 3, 2, 20, 0, tzinfo=UTC),
            released_at=None,
            void_reason=None,
            notes=None,
            created_at=datetime(2026, 3, 2, 20, 0, tzinfo=UTC),
            updated_at=datetime(2026, 3, 2, 20, 0, tzinfo=UTC),
        )
        assert age_in_days(declaration, datetime(2026, 3, 3, 6, 0, tzinfo=UTC)) == 1
        assert age_in_days(declaration, datetime(2026, 3, 2, 23, 0, tzinfo=UTC)) == 0
