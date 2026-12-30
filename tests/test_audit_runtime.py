"""The dependency audit measures the runtime set, and CI runs that audit."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "audit_runtime.py"
CI = ROOT / ".github" / "workflows" / "ci.yml"


def _load() -> object:
    spec = importlib.util.spec_from_file_location("audit_runtime", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit_runtime = _load()


def _names(requirements: list[str]) -> list[str]:
    """The package names, without version specifiers.

    Installing the package rewrites `click>=8.1.7,<9` as `click<9,>=8.1.7`, so the
    specifier text is not stable across an installed and an uninstalled tree; the name
    is, and the name is what this gate is about.
    """
    names = []
    for requirement in requirements:
        name = requirement.split(";")[0]
        for separator in ("==", ">=", "<=", "~=", "!=", ">", "<", "[", " "):
            name = name.split(separator)[0]
        names.append(name.strip())
    return names


class TestRuntimeSet:
    def test_the_runtime_set_is_the_runtime_dependencies(self) -> None:
        # tzdata is marked for Windows only: the platform ships no time zone database there, so
        # a Cairo date cannot be resolved without it. It is a dependency of the platform, not of
        # the tool, which is why it carries the marker rather than being unconditional.
        assert _names(audit_runtime.runtime_requirements()) == [  # type: ignore[attr-defined]
            "click",
            "rich",
            "structlog",
            "tzdata",
        ]

    def test_the_windows_time_zone_dependency_stays_windows_only(self) -> None:
        windows = [
            requirement
            for requirement in audit_runtime.runtime_requirements()  # type: ignore[attr-defined]
            if requirement.startswith("tzdata")
        ]
        assert windows, "tzdata left the runtime set, so Windows cannot resolve Africa/Cairo"
        # Installed metadata writes the marker with double quotes and pyproject with single, so
        # the check is on the marker's meaning rather than on its punctuation.
        marker = windows[0].split(";", 1)[1] if ";" in windows[0] else ""
        assert "platform_system" in marker, marker
        assert "Windows" in marker, marker

    def test_no_development_tool_reaches_the_runtime_set(self) -> None:
        requirements = audit_runtime.runtime_requirements()  # type: ignore[attr-defined]
        leaked = audit_runtime.leaked_dev_tools(requirements)  # type: ignore[attr-defined]
        assert leaked == []

    def test_a_leaked_development_tool_is_caught(self) -> None:
        leaked = audit_runtime.leaked_dev_tools(["click>=8", "pytest>=8.0.0", "ruff"])  # type: ignore[attr-defined]
        assert leaked == ["pytest>=8.0.0", "ruff"]

    def test_an_extra_requirement_is_not_part_of_a_plain_install(self) -> None:
        assert audit_runtime._is_extra('mypy>=1.9.0; extra == "dev"')  # type: ignore[attr-defined]
        assert not audit_runtime._is_extra("click>=8.1.7")  # type: ignore[attr-defined]

    def test_the_pyproject_reader_agrees_with_the_metadata(self) -> None:
        from_pyproject = _names(audit_runtime.from_pyproject())  # type: ignore[attr-defined]
        installed = _names(audit_runtime.runtime_requirements())  # type: ignore[attr-defined]
        assert from_pyproject == installed

    def test_an_unreadable_pyproject_yields_nothing_rather_than_a_wrong_set(self, tmp_path: Path) -> None:
        empty = tmp_path / "pyproject.toml"
        empty.write_text("[project]\nname = 'x'\n", encoding="utf-8")
        assert audit_runtime.from_pyproject(empty) == []  # type: ignore[attr-defined]

    def test_list_mode_prints_the_set_and_returns_zero(self, capsys: object) -> None:
        assert audit_runtime.main(["--list"]) == 0  # type: ignore[attr-defined]
        out = capsys.readouterr().out  # type: ignore[attr-defined]
        assert "click" in out
        assert "structlog" in out


class TestCiUsesIt:
    def test_ci_audits_the_runtime_set(self) -> None:
        text = CI.read_text(encoding="utf-8")
        assert "scripts/audit_runtime.py" in text

    def test_ci_no_longer_audits_the_whole_environment(self) -> None:
        text = CI.read_text(encoding="utf-8")
        assert not re.search(r"run: uv run pip-audit\s*$", text, re.MULTILINE)

    def test_the_audit_step_cannot_be_softened(self) -> None:
        text = CI.read_text(encoding="utf-8")
        block = text.split("scripts/audit_runtime.py")[0].split("- name:")[-1]
        assert "continue-on-error" not in block

    def test_security_md_records_where_a_dev_advisory_goes(self) -> None:
        text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        assert "scripts/audit_runtime.py" in text
        assert "development toolchain" in text
