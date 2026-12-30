"""Does this repository install and pass from nothing?

A suite that only ever runs in the developer's own environment answers a weaker
question than it looks like it does: that environment has every dependency, often at a
version nobody declared. The failure that catches is real - a suite green on the old
machine and four tests red in a fresh virtualenv, because an optional dependency was
never declared at all.

So this script builds a throwaway virtualenv, installs the package the way a user
would (`pip install -e .[dev]`), and runs the whole suite inside it with no inherited
`PYTHONPATH`. It is a CI-only gate: it needs the network, so it blocks a push and
cannot block a tag, and the gate ledger records it as such.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL_EXTRAS = ".[dev]"


def install_commands(python: Path) -> list[list[str]]:
    """The two installs a user does, in the order they do them."""
    return [
        [str(python), "-m", "pip", "install", "--quiet", "--upgrade", "pip"],
        [str(python), "-m", "pip", "install", "--quiet", "-e", INSTALL_EXTRAS],
    ]


def suite_command(python: Path) -> list[str]:
    """The suite, run by the interpreter of the fresh environment."""
    return [str(python), "-m", "pytest", "-q"]


def build_environment(destination: Path) -> Path:
    """A virtualenv with nothing in it but its own pip."""
    venv.EnvBuilder(with_pip=True, clear=True).create(destination)
    return destination / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(command: list[str], cwd: Path, *, env: dict[str, str]) -> int:
    """Run one step, printing what it was, and return its exit code."""
    print("$ " + " ".join(command))
    completed = subprocess.run(command, cwd=cwd, env=env, check=False)  # noqa: S603
    return completed.returncode


def clean_environment() -> dict[str, str]:
    """The caller's environment with the traps removed.

    `PYTHONPATH` and the venv's own variables would let the fresh interpreter import
    the developer's checkout and packages, which is the exact thing being tested.
    """
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTHONPATH", "VIRTUAL_ENV", "PYTHONHOME", "PYTHONSTARTUP"}
    }
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return env


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install from nothing and run the suite.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--keep", action="store_true", help="leave the virtualenv behind")
    options = parser.parse_args(argv)
    root = options.root.resolve()

    destination = Path(tempfile.mkdtemp(prefix="dutyloom-clean-")) / "venv"
    print(f"building a fresh environment in {destination}")
    try:
        python = build_environment(destination)
        env = clean_environment()
        for command in install_commands(python):
            code = run(command, root, env=env)
            if code != 0:
                print(f"the package does not install from nothing (exit {code})")
                return code
        code = run(suite_command(python), root, env=env)
        if code != 0:
            print(f"the suite fails in a fresh environment (exit {code})")
            return code
    finally:
        if not options.keep:
            shutil.rmtree(destination.parent, ignore_errors=True)
    print("the package installs from nothing and the suite passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
