"""The day the suite runs on, whatever day the machine is on.

Most cases type dates into a desk that is open in 2026: a bond valid until 31 December 2026, a
licence for the calendar year. Read against the machine's own clock, those cases answer
differently once that day has passed. So the suite's clock starts at one fixed instant and then
moves at the normal pace, and a case that needs "now" asks here, not the machine.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

DESK_OPENS = datetime(2026, 12, 30, 9, 0, tzinfo=timezone.utc)
_SHIFT: timedelta = DESK_OPENS - datetime.now(tz=timezone.utc)


def desk_now() -> datetime:
    """The suite's present instant: the opening of the desk plus the time the run has taken."""
    return datetime.now(tz=timezone.utc) + _SHIFT
