"""The help text is the only place a broker learns what a plan is, so it has to say it.

`--dry-run` on one door means "show me", on another "do it and undo it"; both are honest, but the
help has to name the promise rather than repeat the flag's name.
"""

from __future__ import annotations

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


def _plan_helps() -> dict[str, str]:
    helps: dict[str, str] = {}
    for path, command in _walk(cli):
        for param in command.params:
            if "--dry-run" in param.opts:
                helps[path] = param.help or ""
    return helps


def test_the_plan_help_promises_something() -> None:
    # Two honest shapes: a preview ("say what would change, without changing it") and the real
    # run rolled back ("record the money and undo it"). The help must say which one it is.
    promises = ("undo", "nothing", "untouched", "rolled back", "no row", "without", "would")
    silent = [
        path
        for path, help_text in _plan_helps().items()
        if not any(word in help_text.lower() for word in promises)
    ]
    assert silent == []


def test_the_plan_help_is_a_sentence() -> None:
    poor = {
        path: help_text
        for path, help_text in _plan_helps().items()
        if len(help_text) < 20 or not help_text.rstrip().endswith(".")
    }
    assert poor == {}
