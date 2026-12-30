"""A release tag has to sit on HEAD, and the history has to be measurable."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from dutyloom.quality.release import bundle, head_tag, tag_name


def _git(root: Path, *args: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed arguments, never user text
        [shutil.which("git") or "git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with one commit and no tag yet."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "--quiet", "--initial-branch", "main")
    _git(root, "config", "user.email", "release@example.test")
    _git(root, "config", "user.name", "Release Test")
    (root / "README.md").write_text("first\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "--quiet", "-m", "chore: first")
    return root


class TestHeadTag:
    def test_a_commit_with_no_tag_reports_none(self, repo: Path) -> None:
        assert head_tag(repo) is None

    def test_a_tag_on_head_is_reported(self, repo: Path) -> None:
        _git(repo, "tag", "-a", tag_name("0.1.0"), "-m", "0.1.0")
        assert head_tag(repo) == "v0.1.0"

    def test_a_tag_behind_head_is_not_reported(self, repo: Path) -> None:
        _git(repo, "tag", "-a", tag_name("0.1.0"), "-m", "0.1.0")
        (repo / "README.md").write_text("second\n", encoding="utf-8")
        _git(repo, "commit", "--quiet", "-am", "docs: second")
        assert head_tag(repo) is None


class TestBundle:
    def test_a_bundle_carries_the_whole_history(self, repo: Path) -> None:
        _git(repo, "tag", "-a", tag_name("0.1.0"), "-m", "0.1.0")
        path = bundle(repo, "0.1.0", destination=repo.parent / "repo.bundle")
        assert path.exists()
        assert path.stat().st_size > 0
        # A bundle a tool cannot verify is a file, not a history.
        _git(repo, "bundle", "verify", str(path))

    def test_the_bundle_name_says_which_release_it_is(self, repo: Path) -> None:
        path = bundle(repo, "0.2.0", destination=None)
        assert path.name.endswith("-v0.2.0.bundle")
        assert path.parent.name == "bundles"
        path.unlink(missing_ok=True)
