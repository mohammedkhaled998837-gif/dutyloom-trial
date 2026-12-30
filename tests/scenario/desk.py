"""The desk the scenario runs at: a clock the test moves, a timezone, and the CLI.

Every step of the day is one call to ``Desk.run``, so the walkthrough reads like the day itself. The
instant moves between steps, because a day is not one moment: the morning lodges, the afternoon pays,
and the last movement of the day lands at 23:30 on the desk's calendar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC, FixedClock
from tests.conftest import CliResult

# A desk in Cairo: two hours ahead of UTC, which is what makes the day edges interesting.
DESK_TZ = "Africa/Cairo"
OPENING = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)


@dataclass
class Desk:
    """One working day, with the clock the test controls."""

    cli: Any
    monkeypatch: Any
    clock: FixedClock
    instant: datetime = field(default=OPENING)

    def at(self, hour: int, minute: int = 0, *, day: int = 2) -> None:
        """Move the desk to a moment on the day, in the desk's own calendar."""
        self.instant = datetime(2026, 3, day, hour, minute, tzinfo=UTC)
        self.clock.set(self.instant)
        self.monkeypatch.setenv("DUTYLOOM_NOW", self.instant.isoformat())

    def later(self, **kwargs: Any) -> None:
        self.instant = self.instant + timedelta(**kwargs)
        self.clock.set(self.instant)
        self.monkeypatch.setenv("DUTYLOOM_NOW", self.instant.isoformat())

    def run(self, *args: str) -> CliResult:
        return self.cli(*args)

    def ok(self, *args: str) -> dict[str, Any]:
        """Run a step that must succeed, and return its payload."""
        result = self.run(*args)
        assert result.code == 0, f"{' '.join(args)}: {result.text}"
        assert result.payload is not None, " ".join(args)
        return result.payload

    def refuses(self, *args: str) -> CliResult:
        """Run a step the desk expects to be refused, and return the refusal."""
        result = self.run(*args)
        assert result.code == 2, f"{' '.join(args)} was not refused: {result.text}"
        return result

    def number(self, payload: dict[str, Any], *keys: str) -> int:
        """Read a money string as cents, wherever the payload keeps it."""
        for key in keys:
            value = payload.get(key)
            if isinstance(value, str) and value.startswith("$"):
                return cents(value)
        raise AssertionError(f"no money under {keys} in {sorted(payload)}")


def cents(text: str) -> int:
    """A money string as whole cents, so two surfaces can be compared exactly."""
    return round(float(text.replace("$", "").replace(",", "")) * 100)
