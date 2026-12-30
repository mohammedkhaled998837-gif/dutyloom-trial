"""The release script: every reason to refuse, and the dry run that writes nothing."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from dutyloom.quality.release import (
    Gate,
    changelog_version,
    package_version,
    preflight,
    run_gates,
    tree_is_clean,
)


def _git(root: Path, *args: str) -> str:
    """Run git with fixed arguments in the scratch repository."""
    git = shutil.which("git") or "git"
    result = subprocess.run(  # noqa: S603 - fixed arguments, no shell
        (git, *args), cwd=root, check=True, capture_output=True, text=True
    )
    return result.stdout


def _repo(tmp_path: Path, *, version: str = "0.8.0", changelog: str = "0.8.0") -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n', encoding="utf-8")
    (root / "CHANGELOG.md").write_text(f"# Changelog\n\n## [{changelog}] - 2026-12-27\n", encoding="utf-8")
    (root / "README.md").write_text("hello\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "tester@example.com")
    _git(root, "config", "user.name", "Tester")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "chore: initial")
    return root


class TestVersions:
    def test_the_package_version_is_read_from_the_project_file(self, tmp_path: Path) -> None:
        assert package_version(_repo(tmp_path)) == "0.8.0"

    def test_the_changelog_version_is_the_newest_entry(self, tmp_path: Path) -> None:
        root = _repo(tmp_path)
        assert changelog_version(root) == "0.8.0"


class TestRefusals:
    def test_a_clean_tree_with_matching_versions_is_accepted(self, tmp_path: Path) -> None:
        assert preflight(_repo(tmp_path), "0.8.0") == []

    def test_uncommitted_work_is_refused(self, tmp_path: Path) -> None:
        root = _repo(tmp_path)
        (root / "README.md").write_text("changed\n", encoding="utf-8")
        rules = {item.rule for item in preflight(root, "0.8.0")}
        assert rules == {"clean_tree"}

    def test_a_package_version_that_disagrees_is_refused(self, tmp_path: Path) -> None:
        root = _repo(tmp_path, version="0.7.9")
        rules = {item.rule for item in preflight(root, "0.8.0")}
        assert "package_version" in rules

    def test_a_changelog_that_disagrees_is_refused(self, tmp_path: Path) -> None:
        root = _repo(tmp_path, changelog="0.7.9")
        rules = {item.rule for item in preflight(root, "0.8.0")}
        assert "changelog_version" in rules

    def test_an_existing_tag_is_refused(self, tmp_path: Path) -> None:
        root = _repo(tmp_path)
        _git(root, "tag", "-a", "v0.8.0", "-m", "already")
        rules = {item.rule for item in preflight(root, "0.8.0")}
        assert rules == {"tag_exists"}

    def test_every_reason_is_reported_in_one_pass(self, tmp_path: Path) -> None:
        root = _repo(tmp_path, version="0.1.0", changelog="0.2.0")
        (root / "README.md").write_text("dirty\n", encoding="utf-8")
        rules = {item.rule for item in preflight(root, "0.8.0")}
        assert rules == {"clean_tree", "package_version", "changelog_version"}


class TestGates:
    def test_a_failing_gate_is_reported_by_name(self, tmp_path: Path) -> None:
        root = _repo(tmp_path)
        failures = run_gates(root, (Gate("broken", ("python", "-c", "raise SystemExit(3)")),))
        assert [item.rule for item in failures] == ["broken"]

    def test_a_passing_gate_reports_nothing(self, tmp_path: Path) -> None:
        root = _repo(tmp_path)
        assert run_gates(root, (Gate("fine", ("python", "-c", "print('ok')")),)) == []


class TestCommand:
    def test_a_dry_run_writes_no_tag(self, tmp_path: Path) -> None:
        root = _repo(tmp_path)
        from scripts import release

        status = release.main(["0.8.0", "--dry-run", "--skip-gates", "--root", str(root)])
        assert status == 0
        assert _git(root, "tag", "--list") == ""

    def test_a_refusal_exits_non_zero(self, tmp_path: Path) -> None:
        root = _repo(tmp_path, version="0.1.0")
        from scripts import release

        assert release.main(["0.8.0", "--skip-gates", "--root", str(root)]) == 1


@pytest.mark.parametrize("version", ["0.8.0"])
def test_the_message_can_be_supplied(tmp_path: Path, version: str) -> None:
    root = _repo(tmp_path)
    from scripts import release

    assert release.main([version, "--dry-run", "--skip-gates", "--message", "x", "--root", str(root)]) == 0


class TestTheCleanTreeGuard:
    """`git status` can call a changed file unchanged, and a tag must not trust it.

    The stat cache compares size and timestamps. Restore an old timestamp after
    editing a file and status reports a clean tree while the content differs - the
    exact shape of a tag cut on work that was never committed.
    """

    def test_a_restored_timestamp_does_not_fool_the_guard(self, tmp_path: Path) -> None:
        root = _repo(tmp_path)
        target = root / "README.md"
        before = target.stat()
        target.write_text("changed content, same size\n", encoding="utf-8")
        # put the old timestamps back so the stat cache sees nothing new
        os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))

        assert tree_is_clean(root) is False
        assert "clean_tree" in {item.rule for item in preflight(root, "0.8.0")}

    def test_a_new_untracked_file_is_work_too(self, tmp_path: Path) -> None:
        root = _repo(tmp_path)
        (root / "NOTES.md").write_text("a thought that was never committed\n", encoding="utf-8")
        assert tree_is_clean(root) is False

    def test_a_committed_tree_is_clean(self, tmp_path: Path) -> None:
        assert tree_is_clean(_repo(tmp_path)) is True


@pytest.fixture
def tagged_repo(tmp_path: Path) -> Path:
    """A repository with a clean tree, a matching version and a tag on HEAD."""
    root = _repo(tmp_path)
    _git(root, "tag", "-a", "v0.1.0", "-m", "0.1.0")
    return root


class TestBundleOnly:
    def test_the_bundle_of_an_existing_tag_can_be_written_afterwards(
        self, tagged_repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # A release cut off between the tag and the bundle leaves a tag with no file
        # to measure; this finishes it without touching the tag.
        from scripts.release import main

        # The destination is named rather than assumed: a test does not write into the home
        # directory of whoever is running it.
        written = tagged_repo.parent / f"{tagged_repo.name}-v0.1.0.bundle"
        args = ["0.1.0", "--bundle-only", "--root", str(tagged_repo), "--bundle-to", str(written)]
        assert main(args) == 0
        assert "bundle" in capsys.readouterr().out
        assert written.exists()

    def test_bundle_only_needs_a_version(self, tagged_repo: Path) -> None:
        from scripts.release import main

        assert main(["--bundle-only", "--root", str(tagged_repo)]) == 2
