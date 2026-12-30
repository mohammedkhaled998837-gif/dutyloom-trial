"""A settings copy keeps every field: an override changes the values it names and nothing else.

`with_overrides` is how the command line reaches the process, and a field it forgets is a field the
command silently loses. This walks the dataclass, so a new field is covered the day it is added.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime
from pathlib import Path

from dutyloom.clock import UTC
from dutyloom.config import Settings


def _settings() -> Settings:
    return Settings(
        db_path=Path("one.db"),
        actor="tester",
        log_level="debug",
        page_size=50,
        output_format="json",
        backup_dir=Path("backups"),
        json_logs=True,
        operator_timezone="Africa/Cairo",
        pinned_now=datetime(2026, 3, 2, 9, 30, tzinfo=UTC),
    )


def test_an_override_keeps_the_fields_it_does_not_name() -> None:
    original = _settings()
    copied = original.with_overrides(actor="someone-else")
    assert copied.actor == "someone-else"
    for field in dataclasses.fields(Settings):
        if field.name == "actor":
            continue
        assert getattr(copied, field.name) == getattr(original, field.name), field.name


def test_a_copy_of_a_copy_is_still_the_same_settings() -> None:
    once = _settings().with_overrides(actor="other")
    twice = once.with_overrides(page_size=10)
    assert twice.actor == "other"
    assert twice.page_size == 10
    assert twice.pinned_now == _settings().pinned_now
