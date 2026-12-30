"""A month's close and a month's volume both count what was lodged in it, so they must agree.

`report month-close` is the number an operator signs; `report volume` is the same month by day. A
declaration lodged in the suite's month has to appear in both, or the signature is on a wrong number.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def test_the_close_and_the_volume_count_the_same_month(
    pinned: FixedClock, seeded: dict[str, str], lodged: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    close = cli("report", "month-close", "--month", "2026-03")
    volume = cli("report", "volume", "--months", "1")
    assert close.code == 0, close.text
    assert volume.code == 0, volume.text
    assert close.payload is not None
    assert volume.payload is not None
    months = [row for row in volume.payload["rows"] if row["month"] == "2026-03"]
    assert months, volume.payload["rows"]
    assert months[0]["lodged"] == close.payload["assessed"]["count"]
