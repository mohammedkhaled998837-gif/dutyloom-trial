"""A number in a report is a number at an instant, so the instant must come from the injected clock.

A report that reads ``datetime.now()`` cannot be replayed: its tests pass at noon and fail at
midnight, and two desks computing the same month get two answers. The areas where a clock decides a
figure are checked here; the clock module owns the system call and everything else asks it.
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "dutyloom"

# Where a clock decides a figure, the wall clock is not allowed to answer.
SCOPES = ("reports", "ledger", "domain", "store")

WALL_CLOCK = re.compile(r"\b(datetime\.(?:now|utcnow|today)|time\.time)\(")


def test_the_figures_never_read_the_wall_clock() -> None:
    offenders = []
    for scope in SCOPES:
        for path in sorted((SRC / scope).rglob("*.py")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if WALL_CLOCK.search(line) and not line.lstrip().startswith("#"):
                    offenders.append(f"{path.relative_to(SRC).as_posix()}:{number}")
    assert offenders == []
