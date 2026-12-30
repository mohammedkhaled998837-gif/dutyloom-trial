"""A stored instant is turned into a day with `day_of`, not with `instant.date()`.

`instant.date()` reads the UTC calendar, which is not the calendar the desk works on: a shipment
that landed at 22:00 in Cairo is a day old the next morning, and `instant.date()` still says the
day before. The rule lives in `dutyloom.clock`, and the sweep that moved every reader onto it is
recorded in `docs/architecture.md`.

This test is the ratchet. Every file that still calls `.date()` is listed with what it is doing,
so a new call cannot arrive unnoticed and a fixed one can be struck off the list.
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "dutyloom"

ALLOWED: dict[str, str] = {}
"""Files still allowed to read a UTC day, and what each is doing.

Empty: the sweep that moved every reader onto `clock.day_of` finished on 2026-12-30. A file that
needs a day from an instant asks `clock` for it.
"""


def _files_calling_date() -> dict[str, int]:
    found: dict[str, int] = {}
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "clock.py":
            continue
        count = path.read_text().count(".date()")
        if count:
            found[str(path.relative_to(SRC))] = count
    return found


class TestTheRatchet:
    def test_no_new_file_starts_calling_date(self) -> None:
        new = sorted(set(_files_calling_date()) - set(ALLOWED))
        assert not new, f"these files started reading a UTC day: {new}"

    def test_the_list_does_not_keep_files_that_stopped(self) -> None:
        stale = sorted(set(ALLOWED) - set(_files_calling_date()))
        assert not stale, f"these files no longer call .date(); strike them off: {stale}"

    def test_the_clock_holds_the_rule(self) -> None:
        clock = (SRC / "clock.py").read_text()
        assert "def day_of(" in clock
        assert "def elapsed_days(" in clock
        assert "def day_window(" in clock


def _instant(node: ast.expr) -> bool:
    """Recognise the desk clock and timestamp fields without flagging date subtraction."""
    if isinstance(node, ast.Name):
        return node.id == "now"
    if isinstance(node, ast.Attribute):
        return node.attr.endswith("_at")
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "now"


def _bad_day_counts(source: str) -> list[int]:
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr == "days":
            delta = node.value
            if (
                isinstance(delta, ast.BinOp)
                and isinstance(delta.op, ast.Sub)
                and (_instant(delta.left) or _instant(delta.right))
            ):
                found.append(node.lineno)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "elapsed_days"
            and len(node.args) < 3
            and not any(arg.arg == "tz" for arg in node.keywords)
        ):
            found.append(node.lineno)
    return found


def test_guard_distinguishes_instants_from_calendar_dates() -> None:
    assert _bad_day_counts("(now - start).days") == [1]
    assert _bad_day_counts("(row.released_at - row.lodged_at).days") == [1]
    assert _bad_day_counts("elapsed_days(start, end)") == [1]
    assert _bad_day_counts("elapsed_days(start, end, tz=zone)") == []
    assert _bad_day_counts("(day_of(end, tz) - day_of(now, tz)).days") == []
    assert _bad_day_counts("(today - instalment.due_on).days") == []


def test_instant_counts_use_the_desk_calendar() -> None:
    violations = [
        f"{path.relative_to(SRC)}:{line}"
        for path in sorted(SRC.rglob("*.py"))
        for line in _bad_day_counts(path.read_text(encoding="utf-8"))
    ]
    assert not violations, f"count desk days with an explicit time zone at {violations}"
