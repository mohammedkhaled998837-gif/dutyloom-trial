"""A report never writes.

The report group is the one surface a broker leaves open on a second screen. A report that opened a
write session could change the book while being read, so this ratchet reads every report callback
and fails if one of them asks for a write.
"""

from __future__ import annotations

import inspect
from typing import Any

import click


def _commands(group: click.Group, prefix: str = "") -> list[tuple[str, click.Command]]:
    found: list[tuple[str, click.Command]] = []
    for name, command in group.commands.items():
        if isinstance(command, click.Group):
            found.extend(_commands(command, f"{prefix}{name} "))
        else:
            found.append((f"{prefix}{name}", command))
    return found


def test_no_report_opens_a_write_session() -> None:
    from dutyloom.cli.app import cli

    offenders = []
    for path, command in _commands(cli.commands["report"]):
        callback: Any = command.callback
        if callback is None:
            continue
        source = inspect.getsource(callback)
        if "app.write()" in source:
            offenders.append(path)
    assert offenders == []


def test_the_report_group_is_not_empty() -> None:
    from dutyloom.cli.app import cli

    assert len(_commands(cli.commands["report"])) > 50
