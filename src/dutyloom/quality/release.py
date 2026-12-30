"""The only path to a tag.

A tag says "this tree was green". Every rule here exists because a tag once said
that about a red tree: the tree had uncommitted work, the version in the package
disagreed with the changelog, or a gate had not actually run. The script refuses in
each of those cases, and refuses to move a tag that already exists - a released
version is history, and history is not edited.

``--dry-run`` runs every check and stops before writing the tag, so the same
verdict is available without touching the repository.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from dutyloom.quality.gate_ledger import GateRecord

TAG_PREFIX = "v"
_VERSION_LINE = re.compile(r'^version\s*=\s*"([^"]+)"', re.MULTILINE)
_CHANGELOG_HEADING = re.compile(r"^##\s*\[?v?([0-9]+\.[0-9]+\.[0-9]+)\]?", re.MULTILINE)


@dataclass(frozen=True)
class Refusal:
    """One reason a release cannot happen, in the words a person can act on."""

    rule: str
    detail: str


@dataclass(frozen=True)
class Gate:
    """One command that has to pass before a tag is written.

    ``split`` marks the gates that can be run as several calls over groups of test
    files. Only the test gate can: a lint or type gate takes the tree, not a list of
    files, and splitting it would measure something else.
    """

    name: str
    command: tuple[str, ...]
    split: bool = False


GATES: tuple[Gate, ...] = (
    # The suite is one long run, and one long run is what gets a release call killed at the
    # tool's time limit. scripts/gate.sh cuts it into windows and remembers the windows that
    # already passed on this commit, so the same command is fast the second time it is asked.
    Gate("tests", ("bash", "scripts/gate.sh", "tests"), split=False),
    Gate("lint", ("ruff", "check", ".")),
    Gate("format", ("ruff", "format", "--check", ".")),
    Gate("types", ("mypy",)),
    Gate("security", ("ruff", "check", "--select", "S", "--ignore", "S608", "src/")),
)


def _git(root: Path, *args: str) -> str:
    """Run git with fixed arguments and no shell."""
    result = subprocess.run(  # noqa: S603 - the arguments are fixed, never user text
        (shutil.which("git") or "git", *args),
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip()


def _git_code(root: Path, *args: str) -> int:
    """Run git and return its exit status, which is the answer for a quiet check."""
    result = subprocess.run(  # noqa: S603 - the arguments are fixed, never user text
        (shutil.which("git") or "git", *args),
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode


def tree_is_clean(root: Path) -> bool:
    """Whether the tree holds nothing uncommitted.

    Not `git status`: its stat cache can report a changed file as unchanged, so a
    tag could be cut on a tree that carries work. Refreshing the index first, then
    asking the two diffs directly, is the answer git itself trusts. Untracked files
    count too - a new file is work that is not committed.
    """
    _git_code(root, "update-index", "--refresh")
    if _git_code(root, "diff", "--quiet") != 0:
        return False
    if _git_code(root, "diff", "--cached", "--quiet") != 0:
        return False
    return not _git(root, "ls-files", "--others", "--exclude-standard")


def package_version(root: Path) -> str:
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    found = _VERSION_LINE.search(text)
    return found.group(1) if found else ""


def changelog_version(root: Path) -> str:
    text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    found = _CHANGELOG_HEADING.search(text)
    return found.group(1) if found else ""


def preflight(root: Path, version: str) -> list[Refusal]:
    """Every reason to refuse, collected in one pass."""
    refusals: list[Refusal] = []
    if not tree_is_clean(root):
        refusals.append(
            Refusal("clean_tree", "the working tree has uncommitted changes; a tag has to point at a commit")
        )
    declared = package_version(root)
    if declared != version:
        refusals.append(
            Refusal("package_version", f"pyproject.toml says {declared or '(none)'}, asked for {version}")
        )
    newest = changelog_version(root)
    if newest != version:
        refusals.append(
            Refusal(
                "changelog_version",
                f"CHANGELOG.md's newest entry is {newest or '(none)'}, asked for {version}",
            )
        )
    name = tag_name(version)
    if _git(root, "tag", "--list", name):
        refusals.append(
            Refusal("tag_exists", f"tag {name} already exists; a released version is never moved")
        )
    return refusals


def run_gates(root: Path, gates: tuple[Gate, ...] = GATES) -> list[Refusal]:
    """Run each gate and report the ones that failed."""
    failures: list[Refusal] = []
    for gate in gates:
        result = subprocess.run(  # noqa: S603 - fixed arguments, never user text
            gate.command, cwd=root, capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            tail = (result.stdout + result.stderr).strip().splitlines()[-3:]
            failures.append(Refusal(gate.name, " / ".join(tail) or f"{gate.name} failed"))
    return failures


def chunked(gate: Gate, parts: int, root: Path) -> list[tuple[str, Gate]]:
    """Split the test gate into independent calls over groups of test files.

    One long run is one long silence: a harness that gives up after two minutes cuts
    it off halfway and the release has no verdict at all. The same tests, the same
    numbers, run as several shorter calls that each record their own result.
    """
    if not gate.split or parts <= 1:
        return [("", gate)]
    files = sorted(path.name for path in (root / "tests").glob("test_*.py"))
    if len(files) < parts:
        return [("", gate)]
    size = (len(files) + parts - 1) // parts
    groups = [files[index : index + size] for index in range(0, len(files), size)]
    commands: list[tuple[str, Gate]] = []
    for number, group in enumerate(groups, start=1):
        command = gate.command + tuple(f"tests/{name}" for name in group)
        commands.append((f"part {number}/{len(groups)}", Gate(gate.name, command)))
    return commands


def run_records(root: Path, gates: tuple[Gate, ...] = GATES, *, parts: int = 1) -> list[GateRecord]:
    """Run every gate, splitting the long one, and record each verdict."""
    records: list[GateRecord] = []
    for gate in gates:
        failures: list[str] = []
        for label, chunk in chunked(gate, parts, root):
            result = subprocess.run(  # noqa: S603 - fixed arguments, never user text
                chunk.command, cwd=root, capture_output=True, text=True, check=False
            )
            if result.returncode == 0:
                continue
            tail = (result.stdout + result.stderr).strip().splitlines()[-3:]
            where = f"{label}: " if label else ""
            failures.append(where + (" / ".join(tail) or "failed"))
        records.append(GateRecord(name=gate.name, passed=not failures, detail=" | ".join(failures)))
    return records


def tag_name(version: str) -> str:
    """The tag for a version, in the repository's own convention."""
    return f"{TAG_PREFIX}{version.lstrip('v')}"


def tag(root: Path, version: str, message: str) -> None:
    _git(root, "tag", "-a", tag_name(version), "-m", message)


def head_tag(root: Path) -> str | None:
    """The tag pointing at HEAD, or None when HEAD is a commit nothing names.

    An outside tool that wants to measure a release reads the tag on the commit it
    was handed. A tag one commit behind is invisible to it, so the release script
    checks this immediately after tagging rather than trusting that it worked.
    """
    if _git_code(root, "describe", "--tags", "--exact-match", "HEAD") != 0:
        return None
    return _git(root, "describe", "--tags", "--exact-match", "HEAD").strip() or None


def bundle(root: Path, version: str, destination: Path | None = None) -> Path:
    """Write the whole history to one file, so it can be measured off this machine.

    A working copy is not a history: a tool that measures a release needs every
    revision of every file, and a bundle carries that in one file without a server.
    """
    # Written under the home directory, not a temporary volume: a bundle is the only
    # copy of a history that a measuring tool sees, and a volume that fails halfway
    # through loses it silently.
    home = Path(tempfile.gettempdir()) if destination else Path.home() / "bundles"
    home.mkdir(parents=True, exist_ok=True)
    path = destination or home / f"{root.name}-{tag_name(version)}.bundle"
    _git(root, "bundle", "create", str(path), "--all")
    return path
