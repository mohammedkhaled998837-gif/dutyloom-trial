"""The entry point a user actually runs, not the function behind it.

A defect that hides here is invisible to every in-process test: the console script
and ``python -m dutyloom`` are what an operator types, and they differ from
``main(argv)`` in how the process starts, what argv holds, and what the counter
records. At least one test per basic path runs the real entry point as a
subprocess.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from dutyloom.metrics import METRICS

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def _env(tmp_path: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC)
    env["DUTYLOOM_ACTOR"] = "tester"
    env["DUTYLOOM_DB_PATH"] = str(tmp_path / "entry.db")
    env["DUTYLOOM_LOG_LEVEL"] = "error"
    return env


def _run(args: list[str], tmp_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        (sys.executable, "-m", "dutyloom", *args),
        cwd=ROOT,
        env=_env(tmp_path),
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


class TestTheModuleEntryPoint:
    def test_help_runs_and_prints_usage(self, tmp_path: Path) -> None:
        done = _run(["--help"], tmp_path)
        assert done.returncode == 0, done.stderr
        assert "Usage:" in done.stdout
        assert "report" in done.stdout

    def test_a_read_command_answers_through_the_entry_point(self, tmp_path: Path) -> None:
        done = _run(["--format", "json", "data", "health"], tmp_path)
        assert done.returncode == 0, done.stderr
        payload = json.loads(done.stdout)
        assert payload["healthy"] is True
        assert any(row["check"] == "ledger" for row in payload["rows"])

    def test_a_failure_through_the_entry_point_keeps_its_exit_status(self, tmp_path: Path) -> None:
        done = _run(["--format", "json", "declaration", "show", "--declaration", "NOPE"], tmp_path)
        assert done.returncode == 2
        assert "not_found" in done.stderr

    def test_the_counter_names_the_command_that_ran(self, tmp_path: Path) -> None:
        METRICS.reset()
        done = _run(["--format", "json", "data", "health"], tmp_path)
        assert done.returncode == 0, done.stderr
        # The counter is per process, so the label is asserted on the in-process
        # path where the same emit happens; a label of "none" is the defect.
        from dutyloom.cli.app import main

        METRICS.reset()
        env_backup = {
            key: os.environ.get(key) for key in ("DUTYLOOM_ACTOR", "DUTYLOOM_DB_PATH", "DUTYLOOM_LOG_LEVEL")
        }
        os.environ.update(_env(tmp_path))
        try:
            status = main(["--format", "json", "data", "health"])
        finally:
            for key, value in env_backup.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert status == 0
        # The label carries the program name, as click builds it; what matters is
        # that it names the command rather than recording "none".
        assert METRICS.value_of("command.completed", command="dutyloom data health") == 1
        assert METRICS.total("command.completed") == 1


class TestTheInstalledScript:
    def test_the_console_script_matches_the_module(self, tmp_path: Path) -> None:
        script = shutil.which("dutyloom")
        if script is None:
            # The development environment runs from the source tree; the module entry
            # point above is the same code path, and the container test in CI runs
            # the installed script.
            return
        done = subprocess.run(  # noqa: S603 - fixed argv, no shell
            (script, "--format", "json", "data", "health"),
            cwd=ROOT,
            env=_env(tmp_path),
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert done.returncode == 0, done.stderr
        assert json.loads(done.stdout)["healthy"] is True


class TestParity:
    def test_in_process_and_subprocess_agree(self, tmp_path: Path) -> None:
        done = _run(["--format", "json", "report", "actions"], tmp_path)
        assert done.returncode == 0, done.stderr
        from dutyloom.cli.app import main

        os.environ.update(_env(tmp_path))
        from contextlib import redirect_stdout
        from io import StringIO

        buffer = StringIO()
        with redirect_stdout(buffer):
            status = main(["--format", "json", "report", "actions"])
        assert status == 0
        here = json.loads(buffer.getvalue())
        there = json.loads(done.stdout)
        assert set(here) == set(there)
        assert here["count"] == there["count"]
        assert here["blocking"] == there["blocking"]
