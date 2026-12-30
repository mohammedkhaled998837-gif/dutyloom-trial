"""How long a facility has left is a count of desk days.

`bond list` and `bond show` each took the UTC date of the validity and of now. A facility that
runs out at 23:00 in Cairo has hours left, not a day, and the desk's count is the one the broker
works to.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from dutyloom.clock import UTC, day_of


class TestTheRule:
    def test_the_day_left_is_the_desk_day(self) -> None:
        cairo = ZoneInfo("Africa/Cairo")
        valid_until = datetime(2026, 3, 20, 21, 0, tzinfo=UTC)
        now = datetime(2026, 3, 18, 9, 0, tzinfo=UTC)
        assert (day_of(valid_until, cairo) - day_of(now, cairo)).days == 2
        assert (day_of(valid_until, UTC) - day_of(now, UTC)).days == 2

    def test_the_boundary_the_desk_sees(self) -> None:
        cairo = ZoneInfo("Africa/Cairo")
        valid_until = datetime(2026, 3, 20, 22, 30, tzinfo=UTC)
        now = datetime(2026, 3, 20, 20, 0, tzinfo=UTC)
        # 20:00 UTC is 22:00 in Cairo on the 20th; 22:30 UTC is 00:30 on the 21st, so the
        # facility ends on the desk's 21st and the desk sees one whole day.
        assert (day_of(valid_until, cairo) - day_of(now, cairo)).days == 1
        assert (day_of(valid_until, UTC) - day_of(now, UTC)).days == 0
