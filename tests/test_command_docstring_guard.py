"""Every command says, in one line, what it is for: the first thing `--help` prints.

A command with no docstring shows the broker an empty line above its options, which reads as an
unfinished tool.
"""

from __future__ import annotations

import inspect

import click

from dutyloom.cli.app import cli


def _walk(group: click.Group, prefix: str = "") -> list[tuple[str, click.Command]]:
    found: list[tuple[str, click.Command]] = []
    for name, command in group.commands.items():
        path = f"{prefix}{name}"
        found.append((path, command))
        if isinstance(command, click.Group):
            found.extend(_walk(command, prefix=f"{path} "))
    return found


def test_every_command_has_a_help_line() -> None:
    blank = [path for path, command in _walk(cli) if not (command.help or "").strip()]
    assert blank == []


def test_the_docstring_is_where_the_help_comes_from() -> None:
    missing = [
        path
        for path, command in _walk(cli)
        if command.callback is not None and not inspect.getdoc(command.callback)
    ]
    assert missing == []
