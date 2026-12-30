"""Every action a workflow runs is pinned to a commit, not to a tag.

A tag is a name its owner can move: a workflow that runs `actions/checkout@v4` runs whatever that
name points at on the morning it runs, with the repository's token in scope. A commit hash cannot
be moved, so the code that runs is the code that was reviewed here.

The comment beside each pin keeps the version readable, because a hash alone tells a reader
nothing about what they are running.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
USES = re.compile(r"uses:\s*([^\s#]+)")

PINNED = re.compile(r"^[^@]+@[0-9a-f]{40}$")


def _uses() -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    for path in WORKFLOWS:
        for line in path.read_text(encoding="utf-8").splitlines():
            match = USES.search(line)
            if match:
                found.append((path, match.group(1)))
    return found


def test_there_is_a_workflow_to_check() -> None:
    assert WORKFLOWS, "no workflows found: the check would pass on nothing"


@pytest.mark.parametrize(("path", "action"), _uses(), ids=lambda value: str(value).split("/")[-1])
def test_every_action_is_pinned_to_a_commit(path: Path, action: str) -> None:
    assert PINNED.match(action), f"{path.name} runs {action}: a tag can be moved, so pin the commit instead"


def test_every_pin_says_which_version_it_is() -> None:
    for path in WORKFLOWS:
        for line in path.read_text(encoding="utf-8").splitlines():
            match = USES.search(line)
            if not match or not PINNED.match(match.group(1)):
                continue
            assert "#" in line, f"{path.name}: {match.group(1)} is pinned without saying its version"
