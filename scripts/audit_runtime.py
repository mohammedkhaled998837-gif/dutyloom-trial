"""Audit what actually ships, not the workbench that builds it.

`pip-audit` with no argument audits the interpreter's whole environment, so a
vulnerability in a development tool - pytest, ruff, pip-audit's own filelock - turns
the build red on a package no user ever installs. That is a gate nobody can fix and
everybody learns to ignore, which is the opposite of a security gate.

This script builds the runtime dependency set instead: the requirements that are
installed alongside the package when a broker runs `pip install dutyloom`. Those are
the ones whose advisories are ours. Anything dev-only that is flagged gets a line in
SECURITY.md naming the package, the advisory and why it never reaches a user.

Usage:
    python scripts/audit_runtime.py            # audit the runtime set
    python scripts/audit_runtime.py --list     # print the set, run nothing
    python scripts/audit_runtime.py --ignore-vuln GHSA-xxxx  # a recorded exception
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = "dutyloom"

#: Names that must never appear in a runtime requirement set. If one does, the
#: extraction is broken and the audit would be measuring the wrong thing.
DEV_ONLY = frozenset(
    {
        "pytest",
        "pytest-cov",
        "hypothesis",
        "mypy",
        "ruff",
        "pip-audit",
        "coverage",
        "filelock",
        "virtualenv",
        "platformdirs",
    }
)


def _is_extra(requirement: str) -> bool:
    """A requirement pulled in by an optional extra is not part of a plain install."""
    return "extra ==" in requirement.replace('"', "").replace("'", "")


def from_installed_metadata() -> list[str]:
    """The runtime requirements the installed package declares, extras removed."""
    try:
        declared = metadata.requires(PACKAGE)
    except metadata.PackageNotFoundError:
        return []
    return [item for item in (declared or []) if not _is_extra(item)]


def from_pyproject(path: Path | None = None) -> list[str]:
    """The same list read straight from pyproject, for a tree that is not installed.

    Only the `[project] dependencies` array is read, and only the shape this project
    writes: one quoted requirement per line inside the brackets. A richer pyproject
    would need a TOML parser, and Python 3.10 has none in the standard library.
    """
    source = (path or ROOT / "pyproject.toml").read_text(encoding="utf-8")
    lines = source.splitlines()
    collected: list[str] = []
    inside = False
    for line in lines:
        stripped = line.strip()
        if not inside:
            if stripped.startswith("dependencies") and stripped.endswith("["):
                inside = True
            continue
        if stripped.startswith("]"):
            break
        value = stripped.rstrip(",").strip().strip('"').strip("'")
        if value and not value.startswith("#"):
            collected.append(value)
    return [item for item in collected if not _is_extra(item)]


def runtime_requirements(path: Path | None = None) -> list[str]:
    """The runtime set, from installed metadata when available, else pyproject."""
    return from_installed_metadata() or from_pyproject(path)


def leaked_dev_tools(requirements: list[str]) -> list[str]:
    """Runtime names that are really development tools, which would mean a bug here."""
    leaked: list[str] = []
    for requirement in requirements:
        name = requirement.split(";")[0]
        for separator in ("==", ">=", "<=", "~=", "!=", ">", "<", "[", " "):
            name = name.split(separator)[0]
        if name.strip().lower() in DEV_ONLY:
            leaked.append(requirement)
    return leaked


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Audit the runtime dependency set only.")
    parser.add_argument("--list", action="store_true", help="Print the runtime set and stop.")
    parser.add_argument(
        "--ignore-vuln",
        action="append",
        default=[],
        metavar="ID",
        help="An advisory recorded in SECURITY.md as not applicable. Repeatable.",
    )
    parser.add_argument(
        "--pyproject",
        type=Path,
        default=None,
        help="Read dependencies from this file instead of the installed metadata.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    requirements = runtime_requirements(args.pyproject)
    if not requirements:
        print("audit_runtime: could not read the runtime dependency set", file=sys.stderr)
        return 2
    leaked = leaked_dev_tools(requirements)
    if leaked:
        print(
            "audit_runtime: development tools in the runtime set: " + ", ".join(leaked),
            file=sys.stderr,
        )
        return 2
    if args.list:
        for requirement in requirements:
            print(requirement)
        return 0

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as handle:
        handle.write("\n".join(requirements) + "\n")
        path = handle.name
    command = [sys.executable, "-m", "pip_audit", "-r", path, "--strict", "--progress-spinner", "off"]
    for advisory in args.ignore_vuln:
        command += ["--ignore-vuln", advisory]
    print("auditing " + ", ".join(requirements))
    try:
        # A constant argv, no shell: the requirements file is ours and the audit
        # binary is the one this interpreter installed.
        completed = subprocess.run(command, check=False)  # noqa: S603
    finally:
        Path(path).unlink(missing_ok=True)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
