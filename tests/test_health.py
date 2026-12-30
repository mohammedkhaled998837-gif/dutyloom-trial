"""The health check: what it reports on a good database and a neglected one."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from dutyloom.clock import FixedClock
from dutyloom.domain import health
from dutyloom.store.db import Store
from dutyloom.store.migrations import apply_migrations
from tests.conftest import PINNED_NOW, CliResult


def test_health_reports_a_fresh_database_as_healthy(cli: Callable[..., CliResult], database: Path) -> None:
    result = cli("data", "health")
    assert result.code == 0
    assert result.payload is not None
    assert result.payload["healthy"] is True
    checks = {row["check"]: row["severity"] for row in result.payload["rows"]}
    assert checks["schema"] == "ok"
    assert checks["integrity"] == "ok"
    assert checks["foreign_keys"] == "ok"
    assert checks["backup"] == "warning"


def test_health_records_a_backup_once_one_exists(
    cli: Callable[..., CliResult], database: Path, tmp_path: Path
) -> None:
    cli("data", "backup", str(tmp_path / "b.sqlite"))
    payload = cli("data", "health").payload
    assert payload is not None
    checks = {row["check"]: row["severity"] for row in payload["rows"]}
    assert checks["backup"] == "ok"


def test_health_counts_open_declarations(cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
    payload = cli("data", "health").payload
    assert payload is not None
    workload = next(row for row in payload["rows"] if row["check"] == "workload")
    assert "1 declaration" in workload["detail"]


def test_an_unmigrated_database_is_an_error(tmp_path: Path) -> None:
    store = Store(tmp_path / "empty.db", clock=FixedClock(PINNED_NOW))
    store.connect()
    report = health.check(store)
    assert report.healthy is False
    assert any(finding.check == "schema" for finding in report.errors)
    assert any(finding.check == "tables" for finding in report.errors)
    store.close()


def test_a_migrated_database_passes_the_schema_check(tmp_path: Path) -> None:
    store = Store(tmp_path / "ok.db", clock=FixedClock(PINNED_NOW))
    apply_migrations(store)
    report = health.check(store)
    assert report.healthy is True
    assert report.to_dict()["errors"] == 0
    store.close()


def test_a_bond_expiring_soon_is_a_warning(cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
    cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        "B-SOON",
        "--kind",
        "surety",
        "--limit",
        "100",
        "--valid-until",
        "2026-03-05T00:00:00Z",
    )
    payload = cli("data", "health").payload
    assert payload is not None
    assert payload["warnings"] >= 1
    assert any(row["check"] == "bonds" for row in payload["rows"])


class TestWriteOffsInHealth:
    def test_health_counts_what_is_still_abandoned(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--reason",
            "customer gone",
        )
        report = cli("data", "health").payload
        assert report is not None
        rows = {row["check"]: row for row in report["rows"]}
        assert "10000 cent(s) still abandoned" in rows["write_offs"]["detail"]

    def test_a_ledger_with_no_write_off_says_so(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        report = cli("data", "health").payload
        assert report is not None
        rows = {row["check"]: row for row in report["rows"]}
        assert rows["write_offs"]["detail"] == "nothing has been written off"
