"""Every command answers `--help`.

A command whose parameters do not build is a command nobody can run, and the parser only fails when
somebody asks it for help. This walks the whole tree once so a broken parameter is caught by the
suite rather than by the broker on the phone.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import click
from click.testing import CliRunner


def _paths(group: click.Group, prefix: str = "") -> Iterator[list[str]]:
    for name, command in group.commands.items():
        path = [*prefix.split(), name] if prefix else [name]
        if isinstance(command, click.Group):
            yield from _paths(command, " ".join(path))
        else:
            yield path


def _env(tmp_path: Path) -> dict[str, str]:
    return {"DUTYLOOM_DB": str(tmp_path / "help.db"), "DUTYLOOM_ACTOR": "tester"}


def test_every_command_answers_help(tmp_path: Path) -> None:
    from dutyloom.cli.app import cli

    runner = CliRunner()
    failures = []
    for path in _paths(cli):
        result = runner.invoke(cli, [*path, "--help"], catch_exceptions=True, env=_env(tmp_path))
        if result.exit_code != 0:
            failures.append((" ".join(path), result.exit_code, str(result.exception)))
    assert failures == []


def test_every_group_answers_help(tmp_path: Path) -> None:
    from dutyloom.cli.app import cli

    runner = CliRunner()
    for name in cli.commands:
        result = runner.invoke(cli, [name, "--help"], catch_exceptions=True, env=_env(tmp_path))
        assert result.exit_code == 0, (name, result.exit_code, result.exception)
