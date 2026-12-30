"""One interest figure per declaration, whichever door asks.

`declaration show` and the aging sheet both charge interest on an unpaid declaration. They read the
same rule but used to read the day off different calendars, so two doors could print two figures
for one debt. Both ask `clock.day_of` and `ledger.balances.interest_for` now; this test holds them
together.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _interest(payload: object) -> str:
    """The first interest figure anywhere in a payload, whatever it is nested under."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key == "interest" and isinstance(value, str):
                return value
            found = _interest(value)
            if found:
                return found
    if isinstance(payload, list):
        for item in payload:
            found = _interest(item)
            if found:
                return found
    return ""


def _money(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


class TestTheFigure:
    def test_the_aging_sheet_and_the_declaration_agree(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        # A late rate, so there is interest to disagree about.
        assert cli("config", "set-late-interest", "--rate", "12%", "--grace-days", "0").code == 0
        shown = cli("declaration", "show", "--declaration", lodged["declaration"]).payload
        aging = cli("report", "aging").payload
        row = next(item for item in aging["rows"] if item["declaration"] == lodged["declaration"])
        assert _interest(shown), "declaration show carries the interest it charges"
        assert _money(_interest(shown)) == _money(_interest(row))
