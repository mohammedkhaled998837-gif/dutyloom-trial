"""The desk fixture: one working day, on a clock the scenario moves."""

from __future__ import annotations

from typing import Any

import pytest

from dutyloom.clock import FixedClock
from tests.scenario.desk import DESK_TZ, OPENING, Desk


@pytest.fixture
def desk(cli: Any, clock: FixedClock, monkeypatch: pytest.MonkeyPatch) -> Desk:
    """A desk in Cairo at eight in the morning, on the suite's clock."""
    monkeypatch.setenv("DUTYLOOM_TZ", DESK_TZ)
    clock.set(OPENING)
    monkeypatch.setenv("DUTYLOOM_NOW", OPENING.isoformat())
    return Desk(cli=cli, monkeypatch=monkeypatch, clock=clock)
