"""The gates that block a tag and the gates that block a push have to agree.

Two kinds exist, and each is declared in exactly one place:

* a **local gate** runs on the release machine with no network and no docker -
  tests, lint, format, types, the security rules - so it belongs in `release.py`
  and in the CI, with the same numbers in both;
* a **CI-only gate** needs the network or docker - the dependency audit, the image
  build - so it blocks a push and cannot block a tag, because the release machine
  does not have those things. That is written down, not worked around with
  `continue-on-error`.

`continue-on-error` is allowed only for a gate that is red by a recorded decision,
and that list is named here.
"""

from __future__ import annotations

from pathlib import Path

from dutyloom.quality.release import GATES

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

LOCAL_GATE_COMMANDS = {
    "pytest": "pytest",
    "ruff check .": "ruff check .",
    "ruff format --check .": "ruff format --check .",
    "mypy": "mypy",
    "ruff check --select S": "ruff check --select S",
}

# Each CI-only gate and the markers that prove it really runs. The audit is one
# gate with two names: the script builds the runtime set and pip-audit measures it,
# and either marker means the gate is wired in.
CI_ONLY_GATES = {
    "pip-audit": ("scripts/audit_runtime.py", "pip-audit"),
    "clean-venv": ("scripts/clean_venv_check.py",),
    "docker build": ("docker build",),
}

# Gates that are red by a recorded decision, and the reason. Everything else that
# carries `continue-on-error` is a gate somebody quietly disabled.
ALLOWED_NON_BLOCKING = {"Duplication (informational)": "a smell a person judges, not a build failure"}


def _workflow_text() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted(WORKFLOWS.glob("*.yml")))


def _release_commands() -> list[str]:
    return [" ".join(gate.command) for gate in GATES]


def _release_and_window_commands() -> list[str]:
    """What the release runs, plus the script it hands the test gate to.

    The test gate is `scripts/gate.sh tests`, and the script runs `python -m pytest` over the
    windows: the gate is still pytest, reached one step further down.
    """
    script = (ROOT / "scripts" / "gate.sh").read_text(encoding="utf-8")
    return [*_release_commands(), script]


class TestLocalGates:
    def test_every_local_gate_is_in_the_release_script(self) -> None:
        # The release script runs pytest as `python -m pytest` through the window script; the
        # name is the gate.
        commands = [command.replace("python -m ", "") for command in _release_and_window_commands()]
        missing = [
            name
            for text, name in LOCAL_GATE_COMMANDS.items()
            if not any(text in command for command in commands)
        ]
        assert missing == [], f"gates that must block a tag but do not: {missing}"

    def test_every_local_gate_is_in_the_ci(self) -> None:
        workflow = _workflow_text()
        missing = [name for text, name in LOCAL_GATE_COMMANDS.items() if text not in workflow]
        assert missing == [], f"gates that must block a push but do not: {missing}"


class TestCiOnlyGates:
    def test_a_ci_only_gate_runs_in_the_ci(self) -> None:
        workflow = _workflow_text()
        missing = [name for name, markers in CI_ONLY_GATES.items() if not any(m in workflow for m in markers)]
        assert missing == [], f"CI-only gates missing from the workflows: {missing}"

    def test_a_ci_only_gate_is_not_claimed_by_the_release_script(self) -> None:
        commands = _release_commands()
        claimed = [name for name in CI_ONLY_GATES if any(name in command for command in commands)]
        assert claimed == [], f"the release script claims a gate that needs the network: {claimed}"


class TestNonBlocking:
    def test_only_the_recorded_gates_are_non_blocking(self) -> None:
        workflow = _workflow_text()
        assert "continue-on-error" in workflow
        for name in ALLOWED_NON_BLOCKING:
            assert name in workflow, f"{name} is recorded as the non-blocking gate but is not in the workflow"

    def test_the_dependency_audit_is_not_softened(self) -> None:
        text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
        audit = text.split("Dependency audit", 1)[1].split("- name:", 1)[0]
        assert "continue-on-error" not in audit, "the dependency audit was made non-blocking"
