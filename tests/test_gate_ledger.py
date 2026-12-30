"""The gate ledger: what ran, on which commit, and whether it can tag it."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from dutyloom.quality import gate_ledger
from dutyloom.quality.gate_ledger import GateRecord, Ledger

GATES = ("tests", "lint")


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
    """A repository with one commit, so the ledger has a real HEAD to bind to."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "--quiet", "--initial-branch", "main")
    _git(root, "config", "user.email", "gates@example.test")
    _git(root, "config", "user.name", "Gate Test")
    (root / "README.md").write_text("first\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "--quiet", "-m", "chore: first")
    return root


def _ledger(root: Path, *, head: str | None = None, passed: bool = True, age: float = 0.0) -> Ledger:
    ledger = Ledger(
        head=head or gate_ledger.head_of(root),
        gates=(GateRecord("tests", passed), GateRecord("lint", passed)),
        written_at=time.time() - age,
    )
    gate_ledger.write(root, ledger)
    return ledger


class TestProblems:
    def test_no_ledger_is_a_problem(self, tmp_path: Path) -> None:
        assert gate_ledger.problems(None, tmp_path, GATES)

    def test_a_fresh_green_ledger_on_this_commit_is_no_problem(self, repo: Path) -> None:
        _ledger(repo)
        assert gate_ledger.problems(gate_ledger.read(repo), repo, GATES) == []

    def test_a_ledger_from_another_commit_is_refused(self, repo: Path) -> None:
        _ledger(repo, head="0" * 40)
        problems = gate_ledger.problems(gate_ledger.read(repo), repo, GATES)
        assert any("HEAD is" in problem for problem in problems)

    def test_a_ledger_missing_a_gate_is_refused(self, repo: Path) -> None:
        only_tests = Ledger(
            head=gate_ledger.head_of(repo),
            gates=(GateRecord("tests", True),),
            written_at=time.time(),
        )
        gate_ledger.write(repo, only_tests)
        problems = gate_ledger.problems(gate_ledger.read(repo), repo, GATES)
        assert any("never ran: lint" in problem for problem in problems)

    def test_a_failed_gate_is_refused(self, repo: Path) -> None:
        _ledger(repo, passed=False)
        problems = gate_ledger.problems(gate_ledger.read(repo), repo, GATES)
        assert any("failed: tests, lint" in problem for problem in problems)

    def test_a_stale_ledger_is_refused(self, repo: Path) -> None:
        _ledger(repo, age=gate_ledger.MAX_AGE_SECONDS + 60)
        problems = gate_ledger.problems(gate_ledger.read(repo), repo, GATES)
        assert any("minutes old" in problem for problem in problems)


class TestIntegrity:
    def test_an_edited_ledger_reads_as_no_ledger(self, repo: Path) -> None:
        _ledger(repo)
        path = gate_ledger.path_for(repo)
        body = json.loads(path.read_text(encoding="utf-8"))
        body["gates"][0]["passed"] = False
        path.write_text(json.dumps(body), encoding="utf-8")
        assert gate_ledger.read(repo) is None

    def test_a_ledger_that_is_not_json_reads_as_no_ledger(self, repo: Path) -> None:
        gate_ledger.path_for(repo).write_text("not json", encoding="utf-8")
        assert gate_ledger.read(repo) is None

    def test_the_ledger_lives_inside_the_git_directory(self, repo: Path) -> None:
        path = gate_ledger.path_for(repo)
        assert ".git" in path.parts
        assert path.name == gate_ledger.LEDGER_NAME
