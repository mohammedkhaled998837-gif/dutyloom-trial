"""The suite runs in windows, and the release asks the script for them.

One call that runs four thousand tests is one call that gets killed at the tool's time limit,
which is how a release ends up with a green tree and no tag. `scripts/gate.sh` cuts the suite into
windows, remembers the windows that already passed on this commit, and is the command the release
runs for its test gate.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from dutyloom.quality.release import GATES

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "gate.sh"


class TestTheScript:
    def test_it_is_there_and_runnable(self) -> None:
        assert SCRIPT.is_file()
        assert os.access(SCRIPT, os.X_OK)

    def test_it_says_what_it_can_do(self) -> None:
        result = subprocess.run(  # noqa: S603 - fixed arguments, never user text
            (shutil.which("bash") or "bash", str(SCRIPT), "nonsense"),
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 2
        assert "usage: scripts/gate.sh" in result.stderr

    def test_status_reads_the_recorded_windows(self) -> None:
        result = subprocess.run(  # noqa: S603 - fixed arguments, never user text
            (shutil.which("bash") or "bash", str(SCRIPT), "status"),
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0
        for name in ("lint", "format", "types", "security", "tests-1"):
            assert name in result.stdout


class TestTheReleaseUsesIt:
    def test_the_test_gate_runs_the_script(self) -> None:
        tests = next(gate for gate in GATES if gate.name == "tests")
        assert tests.command == ("bash", "scripts/gate.sh", "tests")

    def test_the_test_gate_is_not_split_twice(self) -> None:
        tests = next(gate for gate in GATES if gate.name == "tests")
        assert tests.split is False

    def test_every_gate_still_has_a_name_the_ledger_knows(self) -> None:
        assert tuple(gate.name for gate in GATES) == ("tests", "lint", "format", "types", "security")
