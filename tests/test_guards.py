"""Guard tests: the rules that must keep holding as the code grows.

These are cheap, and they catch the mistakes that are expensive to find later: an
internal note committed to the tree, a print left in the domain, a documented
command that the parser does not have, or an import that breaks the layering.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from dutyloom.cli.app import cli

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE = REPO_ROOT / "src" / "dutyloom"
INTERNAL_NOTES = {"STATE.md", "TODO.md", "PLAN.md", "NOTES.md", "SCRATCH.md", "JOURNAL.md"}


def tracked_files() -> list[Path]:
    return [
        path
        for path in REPO_ROOT.rglob("*")
        if path.is_file()
        and ".git" not in path.parts
        and "__pycache__" not in path.parts
        and ".venv" not in path.parts
    ]


def test_no_internal_notes_are_tracked() -> None:
    assert [path.name for path in tracked_files() if path.name in INTERNAL_NOTES] == []


def test_no_environment_file_is_tracked() -> None:
    assert [path.name for path in tracked_files() if path.name == ".env"] == []


def test_no_debug_prints_in_the_source() -> None:
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path in SOURCE.rglob("*.py")
        if re.search(r"^\s*print\(", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    ]
    assert offenders == []


def test_no_todo_markers_in_the_source() -> None:
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path in SOURCE.rglob("*.py")
        if "TODO" in path.read_text(encoding="utf-8") or "FIXME" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


def imports_in(path: Path) -> list[str]:
    """Every module imported by a file, from its real import statements only."""
    text = path.read_text(encoding="utf-8")
    found: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^\s*(?:from|import)\s+([\w.]+)", line)
        if match:
            found.append(match.group(1))
    return found


def test_the_domain_never_imports_the_cli() -> None:
    offenders = [
        path.name
        for path in (SOURCE / "domain").rglob("*.py")
        if any(module.startswith("dutyloom.cli") for module in imports_in(path))
    ]
    assert offenders == []


def test_the_store_never_imports_the_domain_or_the_cli() -> None:
    offenders = [
        path.name
        for path in (SOURCE / "store").rglob("*.py")
        if any(module.startswith(("dutyloom.domain", "dutyloom.cli")) for module in imports_in(path))
    ]
    assert offenders == []


def test_the_spec_layer_imports_nothing_from_the_store() -> None:
    offenders = [
        path.name
        for path in (SOURCE / "spec").rglob("*.py")
        if any(
            module.startswith(("dutyloom.store", "dutyloom.domain", "dutyloom.cli"))
            for module in imports_in(path)
        )
    ]
    assert offenders == []


def test_every_documented_command_exists() -> None:
    """Every command named in docs/commands.md must be a real command path."""
    docs = (REPO_ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"^### `dutyloom ([a-z][a-z0-9 -]*)`", docs, flags=re.MULTILINE))
    assert documented, "docs/commands.md must list commands as ### `dutyloom <path>`"
    runner = CliRunner()
    for path in sorted(documented):
        result = runner.invoke(cli, [*path.split(), "--help"], env={"DUTYLOOM_ACTOR": "docs"})
        assert result.exit_code == 0, f"documented command failed: {path}"


def test_help_lists_every_command_group() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"], env={"DUTYLOOM_ACTOR": "docs"})
    assert result.exit_code == 0
    for group in (
        "trader",
        "tariff",
        "program",
        "quota",
        "fx",
        "shipment",
        "declaration",
        "payment",
        "bond",
        "drawback",
        "licence",
        "report",
        "data",
        "audit",
        "config",
    ):
        assert group in result.output


def test_a_missing_actor_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DUTYLOOM_ACTOR", raising=False)
    runner = CliRunner()
    result = runner.invoke(cli, ["config", "show"])
    assert result.exit_code == 2


# --- guard files and the size of the suite ---------------------------------
# Added after a release replaced a test file instead of extending it: six guards
# disappeared and every gate stayed green. The checks below make both failures
# visible, and docs/guards.md names the pairing.

GUARDS = REPO_ROOT / "docs" / "guards.md"
_TEST_DEF = re.compile(r"^\s*def (test_[a-z0-9_]+)", re.MULTILINE)


def _git(*args: str) -> str:
    git = shutil.which("git") or "git"
    result = subprocess.run(  # noqa: S603 - fixed arguments, no shell
        (git, *args), cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _guard_rows() -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for line in GUARDS.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 3:
            continue
        rows.append((cells[0].strip("`"), cells[1], cells[2].strip("`")))
    return rows


class TestGuardFiles:
    def test_the_table_is_not_empty(self) -> None:
        assert len(_guard_rows()) >= 5

    @pytest.mark.parametrize("row", _guard_rows(), ids=lambda row: row[0])
    def test_every_guarded_file_exists(self, row: tuple[str, str, str]) -> None:
        assert (REPO_ROOT / row[0]).exists(), f"{row[0]} is listed as guarded but is missing"

    @pytest.mark.parametrize("row", _guard_rows(), ids=lambda row: row[0])
    def test_every_named_guard_test_exists(self, row: tuple[str, str, str]) -> None:
        guard = REPO_ROOT / row[2]
        assert guard.exists(), f"{row[2]} does not exist"
        assert _TEST_DEF.search(guard.read_text(encoding="utf-8")), f"{row[2]} holds no tests"

    def test_the_commands_reference_keeps_an_entry_per_command(self) -> None:
        text = (REPO_ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
        assert text.count("### `dutyloom ") > 50

    def test_the_runbook_names_only_commands_that_exist(self) -> None:
        runbook = (REPO_ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")
        known = set(cli.commands)
        named = set(re.findall(r"dutyloom ([a-z][a-z0-9-]*)", runbook))
        unknown = sorted(named - known)
        assert unknown == [], f"the runbook names commands that do not exist: {unknown}"

    def test_the_readme_keeps_its_sections(self) -> None:
        text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        for heading in ("## Install", "## First run", "## Operating it", "## When something goes wrong"):
            assert heading in text, f"README lost {heading}"

    def test_contributing_lists_the_gates_the_ci_runs(self) -> None:
        contributing = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        for command in ("ruff check .", "ruff format --check .", "mypy", "pytest"):
            assert command in contributing, f"CONTRIBUTING no longer lists {command}"
            assert command in workflow, f"CI no longer runs {command}"


class TestTheSuiteDoesNotShrink:
    def _previous_tag(self) -> str:
        # No skip and no early return: this repository has released many times, so a
        # missing previous tag is a broken history, not a reason to measure nothing.
        tag = _git("describe", "--tags", "--abbrev=0", "HEAD~1")
        assert tag, "no previous tag to compare against: the history lost its releases"
        return tag

    def test_no_test_file_from_the_previous_release_is_missing(self) -> None:
        tag = self._previous_tag()
        before = {
            line.split("tests/", 1)[1]
            for line in _git("ls-tree", "-r", "--name-only", tag, "--", "tests").splitlines()
            if line.endswith(".py")
        }
        # Recursive, because the suite has a directory now: the comparison is against the tag's tree,
        # which `git ls-tree -r` walks to the bottom.
        after = {
            path.relative_to(REPO_ROOT / "tests").as_posix() for path in (REPO_ROOT / "tests").rglob("*.py")
        }
        missing = sorted(before - after)
        assert missing == [], f"test files disappeared since {tag}: {missing}"

    def test_no_test_file_lost_cases_since_the_previous_release(self) -> None:
        tag = self._previous_tag()
        regressions: list[str] = []
        for path in sorted((REPO_ROOT / "tests").glob("test_*.py")):
            before = _git("show", f"{tag}:tests/{path.name}")
            if not before:
                continue
            old = len(_TEST_DEF.findall(before))
            new = len(_TEST_DEF.findall(path.read_text(encoding="utf-8")))
            if new < old:
                regressions.append(f"{path.name}: {old} -> {new}")
        assert regressions == [], f"test cases were lost since {tag}: {regressions}"


class TestTheImageCanReportItselfHealthy:
    """The container health check is a command, and commands need an actor.

    Without one the health check exits 2 on a perfectly good database, so the
    container is marked unhealthy for ever and nothing in the test suite notices:
    the check runs in the image, not here.
    """

    def test_the_image_sets_the_actor_the_health_check_needs(self) -> None:
        dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
        assert "HEALTHCHECK" in dockerfile
        assert "DUTYLOOM_ACTOR" in dockerfile, "the image never sets an actor"

    def test_the_health_check_command_runs_with_the_image_environment(self) -> None:
        import os
        import subprocess
        import sys

        env = {
            "PYTHONPATH": str(REPO_ROOT / "src"),
            "DUTYLOOM_ACTOR": "container",
            "DUTYLOOM_DB_PATH": str(REPO_ROOT / "build-health-check.db"),
        }
        try:
            done = subprocess.run(
                (sys.executable, "-m", "dutyloom", "data", "health"),
                cwd=REPO_ROOT,
                env={**os.environ, **env},
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
        finally:
            Path(env["DUTYLOOM_DB_PATH"]).unlink(missing_ok=True)
        assert done.returncode == 0, done.stderr
