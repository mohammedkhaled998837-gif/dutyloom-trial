"""Every monitoring surface has to have something that actually consumes it."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult

ROOT = Path(__file__).resolve().parents[1]


class TestHealthHasAConsumer:
    def test_the_container_health_check_asks_the_database(self) -> None:
        text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        assert "HEALTHCHECK" in text
        assert "dutyloom data health" in text

    def test_compose_runs_the_health_command(self) -> None:
        text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        assert "data" in text
        assert "health" in text

    def test_the_health_command_reports_a_healthy_database(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("data", "health")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["healthy"] is True


class TestPageSizeIsRead:
    def test_the_global_page_size_sets_the_listing_default(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        for index in range(3):
            cli("trader", "add", "--code", f"T{index}", "--name", f"Trader {index}")
        wide = cli("--page-size", "1", "trader", "list")
        assert wide.code == 0, wide.text
        assert len(wide.rows()) == 1

    def test_an_explicit_limit_still_wins(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        for index in range(3):
            cli("trader", "add", "--code", f"T{index}", "--name", f"Trader {index}")
        result = cli("--page-size", "1", "trader", "list", "--limit", "3")
        assert result.code == 0, result.text
        assert len(result.rows()) == 3


class TestBackupDirectoryIsRead:
    def test_backup_without_a_path_uses_the_configured_directory(
        self,
        cli: Callable[..., CliResult],
        seeded: dict[str, str],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("DUTYLOOM_BACKUP_DIR", str(tmp_path))
        result = cli("data", "backup")
        assert result.code == 0, result.text
        assert result.payload is not None
        written = Path(str(result.payload["path"]))
        assert written.parent == tmp_path
        assert written.exists()

    def test_without_a_path_or_a_directory_it_refuses(
        self,
        cli: Callable[..., CliResult],
        seeded: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("DUTYLOOM_BACKUP_DIR", raising=False)
        assert cli("data", "backup").code == 2


class TestMetricsHasAConsumer:
    def test_ci_scrapes_the_exposition(self) -> None:
        text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "data metrics" in text

    def test_the_runbook_names_both_surfaces(self) -> None:
        text = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")
        assert "data health" in text
        assert "data metrics" in text
