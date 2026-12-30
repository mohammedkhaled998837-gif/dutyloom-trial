"""Every command that writes offers a plan, or is listed here with the reason it cannot.

The desk learned the hard way that a door which writes without a plan is a door somebody walks
through by accident. This ratchet reads the command callbacks, so a new write door cannot land
without either a `--dry-run` or a line in the allowlist below.
"""

from __future__ import annotations

import inspect
from collections.abc import Iterator
from typing import Any

import click

# A command whose write is not a change to the book: it writes a file the caller names, and the
# file is the whole answer. A savepoint around it would prove nothing, so these carry no plan - and
# the rule is the prefix, not a list of names, because every export is the same kind of door and a new
# one used to fail this guard until somebody remembered to add it.
FILE_WRITER_PREFIX = "data export-"


def _is_file_writer(path: str) -> bool:
    return path.startswith(FILE_WRITER_PREFIX)


def _commands(group: click.Group, prefix: str = "") -> Iterator[tuple[str, click.Command]]:
    for name, command in group.commands.items():
        if isinstance(command, click.Group):
            yield from _commands(command, f"{prefix}{name} ")
        else:
            yield f"{prefix}{name}", command


def _opens_a_write(command: click.Command) -> bool:
    callback: Any = command.callback
    if callback is None:
        return False
    try:
        source = inspect.getsource(callback)
    except OSError:
        return False
    return "app.write()" in source


def test_every_write_door_offers_a_plan() -> None:
    from dutyloom.cli.app import cli

    missing = sorted(
        path
        for path, command in _commands(cli)
        if _opens_a_write(command)
        and not _is_file_writer(path)
        and not any(param.name == "dry_run" for param in command.params)
    )
    assert missing == []


def test_the_allowlist_holds_only_file_writers() -> None:
    from dutyloom.cli.app import cli

    commands = dict(_commands(cli))
    writers = [path for path in commands if _is_file_writer(path)]
    assert writers, "the prefix stopped matching any door: the allowlist is measuring nothing"
    for path in writers:
        # An export writes a file the caller named, so it takes a path and offers --force: that is
        # what makes it a file writer rather than a change to the book.
        names = {param.name for param in commands[path].params}
        assert "path" in names, path
        assert any(param.name == "force" for param in commands[path].params), path
