"""The `--dry-run` flag is a promise about a write, so it belongs only where something is written.

A read command that offers it teaches the broker that the flag is decoration; a write command that
hides it leaves them no way to look before they leap. Both directions are checked against the parser
and the page, not against a list kept by hand.
"""

from __future__ import annotations

import inspect
import re
import sys
from pathlib import Path

import click

from dutyloom.cli.app import cli

DOCS = Path(__file__).resolve().parents[1] / "docs" / "commands.md"


def _walk(group: click.Group, prefix: str = "") -> list[tuple[str, click.Command]]:
    found: list[tuple[str, click.Command]] = []
    for name, command in group.commands.items():
        path = f"{prefix}{name}"
        found.append((path, command))
        if isinstance(command, click.Group):
            found.extend(_walk(command, prefix=f"{path} "))
    return found


def _has_dry_run(command: click.Command) -> bool:
    return any("--dry-run" in param.opts for param in command.params)


def _source(command: click.Command) -> str:
    """The callback's own body, plus any same-module helper it delegates to."""
    callback = command.callback
    if callback is None:
        return ""
    text = inspect.getsource(callback)
    module = sys.modules[callback.__module__]
    for name in set(re.findall(r"\b(_[a-z][a-z_]*)\(", text)):
        helper = getattr(module, name, None)
        if callable(helper):
            try:
                text += inspect.getsource(helper)
            except (OSError, TypeError):
                continue
    return text


def _needs_no_plan(path: str) -> bool:
    """The export commands write one audit row; there is nothing in them for a plan to roll back."""
    return path.startswith("data export-")


def _writes(command: click.Command) -> bool:
    """A door writes if it opens a session for writing or plans through the shared helper."""
    source = _source(command)
    return "app.write()" in source or "plan_or_apply(" in source


def test_only_a_writing_command_offers_a_plan() -> None:
    liars = []
    for path, command in _walk(cli):
        if not _has_dry_run(command):
            continue
        if not _writes(command):
            liars.append(path)
    assert liars == [], f"these commands plan a write they do not make: {liars}"


def test_every_writing_command_offers_a_plan() -> None:
    quiet = []
    for path, command in _walk(cli):
        if not _writes(command) or _needs_no_plan(path):
            continue
        if not _has_dry_run(command):
            quiet.append(path)
    assert quiet == []


def test_the_page_names_the_flag_wherever_it_exists() -> None:
    text = DOCS.read_text(encoding="utf-8")
    parts = re.split(r"^### `dutyloom (.+?)`$", text, flags=re.M)
    sections = dict(zip(parts[1::2], parts[2::2], strict=False))
    missing = []
    for path, command in _walk(cli):
        if not _has_dry_run(command):
            continue
        body = sections.get(path)
        if body is None or "`--dry-run`" not in body:
            missing.append(path)
    assert missing == []
