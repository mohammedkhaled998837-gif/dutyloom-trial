"""A command typed in a fenced example has to exist: the page is where people copy from.

Prose can drift quietly; a pasted example cannot. Every ``dutyloom ...`` line inside a bash block is
walked through the parser, flags and all, so a renamed or removed command shows up as a red test.
"""

from __future__ import annotations

import re
from pathlib import Path

import click

from dutyloom.cli.app import cli

DOCS = Path(__file__).resolve().parents[1] / "docs" / "commands.md"
BLOCK = re.compile(r"```(?:bash|console|sh)\n(.*?)```", re.S)
LINE = re.compile(r"^\s*(?:\$ )?dutyloom (.+)$", re.M)


def _examples() -> list[tuple[str, ...]]:
    text = DOCS.read_text(encoding="utf-8")
    found: list[tuple[str, ...]] = []
    for block in BLOCK.findall(text):
        for line in LINE.findall(block):
            found.append(tuple(part for part in line.split() if not part.startswith("#")))
    return found


def test_every_example_names_a_real_command() -> None:
    missing = []
    for words in _examples():
        command: click.Command = cli
        for word in words:
            if word.startswith("-"):
                break
            if not isinstance(command, click.Group) or word not in command.commands:
                missing.append(" ".join(words))
                break
            command = command.commands[word]
    assert missing == []


def test_there_are_examples_to_check() -> None:
    assert len(_examples()) > 10
