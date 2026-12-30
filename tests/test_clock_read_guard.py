"""Nothing outside `clock` reads the wall clock for a decision.

A command or a report that calls `datetime.now()` itself cannot be tested with a fixed clock, and
in production it disagrees with the session about what time it is: the audit row says one instant
and the report that reads it another. The three places below are not decisions - an id needs a
timestamp before any session exists, a telemetry line needs the moment it was written, and a file
name needs a stamp - and each says so where it is used.

`clock.utc_now()` and the session's clock are the way to ask.
"""

from __future__ import annotations

from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "dutyloom"

ALLOWED = {
    "ids.py": "an id carries a timestamp, and ids are minted before a session exists",
    "telemetry/ledger.py": "a telemetry line is stamped when it is written, not by a session",
    "quality/gate_ledger.py": "the gate ledger measures its own age against the real clock",
}


def _reading_the_clock() -> set[str]:
    found: set[str] = set()
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "clock.py":
            continue
        text = path.read_text()
        if "datetime.now(" in text or "utcnow(" in text or "time.time()" in text:
            found.add(path.relative_to(SRC).as_posix())
    return found


class TestTheGuard:
    def test_no_new_module_reads_the_wall_clock(self) -> None:
        new = sorted(_reading_the_clock() - set(ALLOWED))
        assert not new, f"these modules read the wall clock; ask the session instead: {new}"

    def test_the_list_has_no_stale_entries(self) -> None:
        stale = sorted(set(ALLOWED) - _reading_the_clock())
        assert not stale, f"these modules stopped reading the clock; strike them off: {stale}"
