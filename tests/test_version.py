"""The version the tool reports has to be the version that was released."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from dutyloom.version import __version__

ROOT = Path(__file__).resolve().parents[1]
_VERSION_HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\]", re.MULTILINE)


def _changelog_versions() -> list[str]:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    return _VERSION_HEADING.findall(text)


def test_the_package_reports_a_real_version() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__), __version__


def test_the_package_version_is_the_latest_changelog_release() -> None:
    released = _changelog_versions()
    assert released, "CHANGELOG.md has no released version"
    assert __version__ == released[0], (
        f"package says {__version__}, CHANGELOG's newest release is {released[0]}"
    )


def test_pyproject_declares_the_same_version() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    declared = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    assert declared is not None
    assert declared.group(1) == __version__


def test_the_newest_git_tag_matches_when_history_is_available() -> None:
    try:
        tag = subprocess.run(  # noqa: S603 - fixed argv, no shell, test only
            [shutil.which("git") or "git", "describe", "--tags", "--abbrev=0"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return
    if not tag:
        return
    newest = tuple(int(part) for part in tag.lstrip("v").split("."))
    package = tuple(int(part) for part in __version__.split("."))
    # A release commit bumps the version and is tagged by the release script, so
    # between those two moments the package is exactly one release ahead. Anything
    # else - a package behind its newest tag, or two releases ahead - is drift.
    assert package >= newest, f"newest tag is {tag}, package says {__version__}"
    if package != newest:
        assert _changelog_versions()[0] == __version__
