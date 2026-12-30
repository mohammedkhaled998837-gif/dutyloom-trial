"""Every option `docs/commands.md` names exists on the command it is written under.

A broker reads the page, types the flag and gets "no such option". The page is also where a flag is
explained, so it drifts the moment a command grows or loses one. This walks the page section by
section and asks the parser.
"""

from __future__ import annotations

import re
from pathlib import Path

import click

DOCS = Path(__file__).resolve().parents[1] / "docs" / "commands.md"

# Flags that belong to another command and are named here on purpose, as a cross reference.
CROSS_REFERENCES = {
    ("payment allocate", "--no-allocate"): "points at `payment record --no-allocate`",
    ("report fx", "--min-interest"): "points at `report exceptions --min-interest`",
    ("config set-write-off-limit", "--approved-by"): "points at `declaration write-off --approved-by`",
}

GLOBAL_FLAGS = {"--format", "--db", "--actor", "--page-size", "--help", "--json"}


def _sections() -> list[tuple[str, str]]:
    text = DOCS.read_text(encoding="utf-8")
    parts = re.split(r"^### `dutyloom (.+?)`$", text, flags=re.M)
    return list(zip(parts[1::2], parts[2::2], strict=False))


def _options(path: str) -> set[str] | None:
    from dutyloom.cli.app import cli

    command: click.Command = cli
    for part in path.split():
        if not isinstance(command, click.Group) or part not in command.commands:
            return None
        command = command.commands[part]
    return {opt for param in command.params for opt in param.opts}


def test_every_documented_flag_exists() -> None:
    missing = []
    for name, body in _sections():
        options = _options(name)
        assert options is not None, f"docs name a command the parser does not have: {name}"
        for flag in sorted(set(re.findall(r"`(--[a-z0-9-]+)", body))):
            if flag in GLOBAL_FLAGS or (name, flag) in CROSS_REFERENCES:
                continue
            if flag not in options:
                missing.append(f"{name} {flag}")
    assert missing == []


def test_the_cross_references_still_point_somewhere() -> None:
    sections = dict(_sections())
    for (name, _flag), reason in CROSS_REFERENCES.items():
        assert name in sections, reason
