"""The clean-environment gate: what it runs, and that it cannot see the checkout."""

from __future__ import annotations

import importlib.util
import os
import venv
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "clean_venv_check.py"
CI = ROOT / ".github" / "workflows" / "ci.yml"


def _load() -> object:
    spec = importlib.util.spec_from_file_location("clean_venv_check", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = _load()


class TestCommands:
    def test_the_install_is_the_one_a_user_runs(self) -> None:
        commands = check.install_commands(Path("/v/bin/python"))  # type: ignore[attr-defined]
        assert commands[-1][-2:] == ["-e", ".[dev]"]

    def test_pip_is_upgraded_before_the_install(self) -> None:
        commands = check.install_commands(Path("/v/bin/python"))  # type: ignore[attr-defined]
        assert commands[0][-1] == "pip"

    def test_the_suite_runs_with_the_fresh_interpreter(self, tmp_path: Path) -> None:
        with patch.object(venv.EnvBuilder, "create") as create:
            python = check.build_environment(tmp_path)  # type: ignore[attr-defined]
        create.assert_called_once_with(tmp_path)
        expected = tmp_path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        assert python == expected
        command = check.suite_command(python)  # type: ignore[attr-defined]
        assert command == [str(expected), "-m", "pytest", "-q"]


class TestIsolation:
    def test_the_caller_pythonpath_is_not_inherited(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("PYTHONPATH", "src")
        monkeypatch.setenv("VIRTUAL_ENV", "/somewhere")
        env = check.clean_environment()  # type: ignore[attr-defined]
        assert "PYTHONPATH" not in env
        assert "VIRTUAL_ENV" not in env

    def test_the_environment_keeps_what_pip_needs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # The value is a variable's contents, not a path this machine has: the reviewer is right that
        # it is not the mistake the rule is about, so it stays as it reads.
        monkeypatch.setenv("HOME", "/home/someone")
        env = check.clean_environment()  # type: ignore[attr-defined]
        assert env["HOME"] == "/home/someone"
        assert env["PIP_DISABLE_PIP_VERSION_CHECK"] == "1"


class TestWiring:
    def test_ci_runs_the_clean_environment_gate(self) -> None:
        assert "scripts/clean_venv_check.py" in CI.read_text(encoding="utf-8")

    def test_the_dev_extras_are_pinned_to_a_range(self) -> None:
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        dev = text.split("dev = [", 1)[1].split("]", 1)[0]
        for line in dev.strip().splitlines():
            if line.strip().startswith("#"):
                continue
            requirement = line.strip().strip('",')
            assert requirement, line
            assert "<" in requirement, f"an open version range: {requirement}"

    def test_the_runtime_dependencies_are_pinned_to_a_range(self) -> None:
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        runtime = text.split("dependencies = [", 1)[1].split("]", 1)[0]
        for line in runtime.strip().splitlines():
            if line.strip().startswith("#"):
                continue
            requirement = line.strip().strip('",')
            assert requirement, line
            assert "<" in requirement, f"an open version range: {requirement}"
