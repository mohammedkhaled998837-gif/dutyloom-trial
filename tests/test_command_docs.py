"""The command reference has to describe the commands that exist."""

from __future__ import annotations

from pathlib import Path

from dutyloom.cli.app import cli

DOC = Path(__file__).resolve().parents[1] / "docs" / "commands.md"


def _documented() -> str:
    return DOC.read_text(encoding="utf-8")


def _commands() -> list[str]:
    names: list[str] = []
    for name, command in sorted(cli.commands.items()):
        subcommands = getattr(command, "commands", None)
        if subcommands:
            names.extend(f"dutyloom {name} {sub}" for sub in sorted(subcommands))
        else:
            names.append(f"dutyloom {name}")
    return names


def test_every_command_has_an_entry() -> None:
    documented = _documented()
    missing = [name for name in _commands() if f"### `{name}`" not in documented]
    assert missing == [], f"commands missing from docs/commands.md: {missing}"


def test_the_reference_lists_nothing_that_no_longer_exists() -> None:
    documented = _documented()
    commands = set(_commands())
    written = {line.strip()[4:-1].strip("`") for line in documented.splitlines() if line.startswith("### `")}
    stale = sorted(written - commands)
    assert stale == [], f"docs/commands.md documents commands that do not exist: {stale}"


def test_each_command_is_documented_exactly_once() -> None:
    """A second entry for one command is a stale copy the reader cannot tell from the first."""
    documented = _documented()
    written = [line.strip()[4:-1].strip("`") for line in documented.splitlines() if line.startswith("### `")]
    repeated = sorted({name for name in written if written.count(name) > 1})
    assert repeated == [], f"docs/commands.md documents these commands more than once: {repeated}"


def test_every_entry_says_what_the_exit_status_means() -> None:
    """Every command's entry carries an `Exit:` line, because a script gates on it."""
    documented = _documented()
    sections = documented.split("### `")[1:]
    silent = [section.split("`", 1)[0] for section in sections if "Exit:" not in section.split("### ")[0]]
    assert silent == [], f"these entries never say what the exit status means: {silent}"
