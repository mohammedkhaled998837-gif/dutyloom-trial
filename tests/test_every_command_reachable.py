"""Every command has to be reachable from the parser, and named where it is sold.

Two gaps this closes:

* a command documented and announced in the CHANGELOG that was never attached to
  the parser, so a user typing it got "invalid choice" and every service-level test
  still passed;
* a surface announced in a release with nothing in the suite that reaches it.

Both are checked from the command tree itself, not from a list somebody maintains.
"""

from __future__ import annotations

import re
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from dutyloom.cli.app import cli

pytestmark = pytest.mark.slow

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
# `dutyloom report actions` inside backticks in prose, or a bare command in a line
# of a shell example.
_ANNOUNCED = re.compile(r"`dutyloom ([a-z][a-z0-9-]*(?: [a-z][a-z0-9-]*)?)")


def _paths() -> list[tuple[str, ...]]:
    """Every leaf command, as the argv a user would type."""
    found: list[tuple[str, ...]] = []

    def walk(group: click.Group, prefix: tuple[str, ...]) -> None:
        for name, command in sorted(group.commands.items()):
            path = (*prefix, name)
            if isinstance(command, click.Group):
                walk(command, path)
            else:
                found.append(path)

    walk(cli, ())
    return found


def _label(path: tuple[str, ...]) -> str:
    return " ".join(path)


def _resolve(path: tuple[str, ...]) -> click.Command | None:
    node: click.Command | click.Group = cli
    for part in path:
        if not isinstance(node, click.Group):
            return None
        node = node.commands.get(part)
        if node is None:
            return None
    return node


class TestReachable:
    def test_the_tree_is_not_empty(self) -> None:
        assert len(_paths()) > 50

    @pytest.mark.parametrize("path", _paths(), ids=_label)
    def test_every_command_answers_help_through_argv(
        self, path: tuple[str, ...], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        # The parser refuses to start without an actor, which is a property of the
        # tool rather than of this check, so the check supplies one.
        monkeypatch.setenv("DUTYLOOM_ACTOR", "tester")
        monkeypatch.setenv("DUTYLOOM_DB_PATH", str(tmp_path / "reachable.db"))
        runner = CliRunner()
        result = runner.invoke(cli, [*path, "--help"], prog_name="dutyloom")
        assert result.exit_code == 0, result.output

    @pytest.mark.parametrize("path", _paths(), ids=_label)
    def test_every_command_is_in_the_reference(self, path: tuple[str, ...]) -> None:
        documented = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
        assert f"### `dutyloom {' '.join(path)}`" in documented


class TestAnnouncedSurfaces:
    def test_every_command_the_changelog_announces_exists(self) -> None:
        text = CHANGELOG.read_text(encoding="utf-8")
        known = set(_paths())
        announced = {tuple(match.group(1).split(" ")) for match in _ANNOUNCED.finditer(text)}
        unknown = sorted(" ".join(parts) for parts in announced if parts not in known)
        assert unknown == [], f"CHANGELOG names commands that do not exist: {unknown}"

    def test_every_announced_command_has_a_test_that_runs_it(self) -> None:
        text = CHANGELOG.read_text(encoding="utf-8")
        suite = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted((ROOT / "tests").glob("*.py"))
            if path.name != Path(__file__).name
        )
        missing: list[str] = []
        for match in _ANNOUNCED.finditer(text):
            parts = match.group(1).split(" ")
            if len(parts) < 2:
                continue
            quoted = ", ".join(f'"{part}"' for part in parts[:2])
            if quoted not in suite:
                missing.append(" ".join(parts))
        assert missing == [], f"announced but never run through the parser: {sorted(set(missing))}"
