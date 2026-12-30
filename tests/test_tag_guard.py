"""A release is a tag on the commit that shipped it; a run that forgets one leaves the work unmarked.

The suite asks git for the newest tag and compares it with the version the package ships. Where git
or the tags are unavailable the check stands aside rather than failing for the wrong reason.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_GIT = shutil.which("git") or "git"


def _git(*args: str) -> str:
    result = subprocess.run(  # noqa: S603 - fixed argv, no shell, git from PATH
        [str(_GIT), *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        pytest.skip(f"git cannot answer here: {result.stderr.strip()}")
    return result.stdout.strip()


def _shipped() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return text.split('version = "')[1].split('"')[0]


def _tags() -> list[str]:
    tags = [tag for tag in _git("tag", "--list", "v*").splitlines() if tag.startswith("v")]
    if not tags:
        pytest.skip("this checkout carries no release tags")
    return tags


def _newest() -> str:
    return max(_tags(), key=lambda tag: tuple(int(part) for part in tag[1:].split(".")))


def test_the_newest_tag_never_runs_ahead_of_the_tree() -> None:
    """A tag is a promise about a commit that exists; a version ahead of the tree has no commit."""
    newest = _newest()
    shipped = tuple(int(part) for part in _shipped().split("."))
    tagged = tuple(int(part) for part in newest[1:].split("."))
    assert tagged <= shipped, f"the newest tag is {newest} and the tree ships {_shipped()}"


def test_the_newest_tag_is_on_this_history() -> None:
    """A tag on a commit that is not an ancestor of HEAD marks work this line does not contain."""
    newest = _newest()
    ancestry = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [str(_GIT), "merge-base", "--is-ancestor", newest, "HEAD"], cwd=ROOT, check=False
    )
    assert ancestry.returncode == 0, f"{newest} is not an ancestor of HEAD"
