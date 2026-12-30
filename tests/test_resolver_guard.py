"""A trader code and a declaration number are resolved the same way on every door.

Two lookups mean two answers: one door accepts a code the other refuses, or one trims the case and
the other does not. `require_trader` and `require_declaration` are the single place that decides what
a reference means, and every command that takes one goes through them.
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


def _params(command: click.Command) -> set[str]:
    return {param.name or "" for param in command.params}


def _source(command: click.Command) -> str:
    callback = command.callback
    return "" if callback is None else inspect.getsource(callback)


# A command may ask the resolver or hand the code to a domain object that owns the rule; what it may
# not do is run its own query and decide for itself what a missing trader means.
OWN_LOOKUP = ("traders.by_code(", "traders.get(", "traders.find(", "traders.one(")


def _looks_it_up_itself(command: click.Command) -> bool:
    source = _source(command)
    return any(marker in source for marker in OWN_LOOKUP)


def test_a_trader_reference_goes_through_the_one_resolver() -> None:
    loose = []
    for path, command in _walk(cli):
        if "trader_code" not in _params(command) and "trader" not in _params(command):
            continue
        if command.callback is None:
            continue
        if _looks_it_up_itself(command):
            loose.append(path)
    assert loose == []


def test_a_declaration_reference_goes_through_the_one_resolver() -> None:
    loose = []
    for path, command in _walk(cli):
        if "declaration" not in _params(command):
            continue
        if command.callback is None:
            continue
        if "require_declaration(" not in _source(command):
            loose.append(path)
    assert loose == []
