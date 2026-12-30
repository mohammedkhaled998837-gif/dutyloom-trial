"""No CLI module grows past the size a reviewer can hold in one sitting.

The reports commands started as one file and were split once before. This test is the
thing that stops the same drift happening quietly: a module that crosses the limit has to
be split in the release that crosses it, not left for the next reader to untangle.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MODULE_LIMIT = 250
COMMANDS = Path(__file__).resolve().parent.parent / "src" / "dutyloom" / "cli" / "commands"


def _sizes() -> list[tuple[str, int]]:
    return sorted(
        ((path.name, len(path.read_text(encoding="utf-8").splitlines())) for path in COMMANDS.glob("*.py")),
        key=lambda item: item[1],
        reverse=True,
    )


def test_the_commands_package_is_where_we_think_it_is() -> None:
    assert COMMANDS.is_dir()
    assert (COMMANDS / "reports_ops.py").is_file()


@pytest.mark.parametrize(("name", "lines"), _sizes())
def test_no_command_module_is_too_long(name: str, lines: int) -> None:
    assert lines <= MODULE_LIMIT, f"{name} is {lines} lines; split it before adding more"


def test_every_split_reports_module_stays_small() -> None:
    sizes = dict(_sizes())
    for name in (
        "reports_ops.py",
        "reports_ledger.py",
        "reports_changes.py",
        "reports_debt.py",
        "reports_duty.py",
        "reports_flow.py",
        "reports_gate.py",
    ):
        assert sizes[name] <= MODULE_LIMIT, f"{name} is {sizes[name]} lines"
