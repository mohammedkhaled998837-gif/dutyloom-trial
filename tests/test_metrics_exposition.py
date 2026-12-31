"""Database gauges and the process counter registry in Prometheus output."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dutyloom.metrics import Metrics, _escape_label, _metric_name
from dutyloom.store import migrations
from tests.conftest import CliResult
from tests.test_entry_points import _run


class TestNames:
    def test_a_dotted_name_becomes_a_valid_metric_name(self) -> None:
        assert _metric_name("dutyloom", "command.completed") == "dutyloom_command_completed"

    def test_a_prefix_is_optional(self) -> None:
        assert _metric_name("", "command.failed") == "command_failed"

    def test_label_values_are_escaped(self) -> None:
        assert _escape_label('a"b\\c') == 'a\\"b\\\\c'


class TestExposition:
    def test_a_counter_renders_with_its_type_and_labels(self) -> None:
        metrics = Metrics()
        metrics.record("command.completed", command="trader.add")
        text = metrics.exposition()
        assert "# TYPE dutyloom_command_completed counter" in text
        assert 'dutyloom_command_completed{command="trader.add"} 1' in text

    def test_an_empty_registry_renders_nothing(self) -> None:
        assert Metrics().exposition() == ""

    def test_the_type_line_is_written_once_per_metric(self) -> None:
        metrics = Metrics()
        metrics.record("command.completed", command="a")
        metrics.record("command.completed", command="b")
        text = metrics.exposition()
        assert text.count("# TYPE dutyloom_command_completed counter") == 1
        assert text.count("dutyloom_command_completed{") == 2

    def test_a_counter_without_labels_has_no_braces(self) -> None:
        metrics = Metrics()
        metrics.record("sweep.runs")
        assert "dutyloom_sweep_runs 1" in metrics.exposition()

    def test_counters_only_move_forward(self) -> None:
        metrics = Metrics()
        metrics.record("x", value=3)
        metrics.record("x", value=2)
        assert metrics.value_of("x") == 5


class TestCommand:
    def test_json_lists_the_counters(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("trader", "add", "--code", "OTHER", "--name", "Other Ltd")
        result = cli("data", "metrics")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["counters"] >= 1

    def test_prometheus_output_carries_the_type_line(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("trader", "add", "--code", "OTHER", "--name", "Other Ltd")
        result = cli("data", "metrics", "--output", "prometheus")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert "# TYPE dutyloom_" in str(result.payload["exposition"])

        text = result.payload["exposition"]
        assert text.index("# TYPE dutyloom_healthy gauge") < text.index(
            "# TYPE dutyloom_command_completed counter"
        )


def _scrape(database: Path) -> list[str]:
    # The entry point's default database is different. Only --db selects this ledger.
    done = _run(["--db", str(database), "data", "metrics", "--output", "prometheus"], database.parent)
    assert done.returncode == 0, done.stderr
    assert "# TYPE dutyloom_" in done.stdout
    assert " counter" not in done.stdout
    return done.stdout.splitlines()


def test_scrape_leaves_an_unmigrated_database_alone(database: Path) -> None:
    database.touch()
    lines = _scrape(database)
    assert database.stat().st_size == 0
    assert "dutyloom_healthy 0" in lines
    assert "dutyloom_schema_version 0" in lines
    assert 'dutyloom_health_check_ok{check="schema",severity="error"} 0' in lines
    assert 'dutyloom_health_check_ok{check="tables",severity="error"} 0' in lines
    assert not any(
        line.startswith(("dutyloom_open_declarations", "dutyloom_expiring_bonds")) for line in lines
    )


def test_scrape_reports_the_installed_version_without_upgrading(
    cli: Callable[..., CliResult],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with monkeypatch.context() as old:
        old.setattr(migrations, "MIGRATIONS", migrations.MIGRATIONS[:26])
        assert cli("data", "health").code == 0
    before = db_fingerprint(database)
    lines = _scrape(database)
    assert db_fingerprint(database) == before
    assert "dutyloom_schema_version 26" in lines
    assert 'dutyloom_health_check_ok{check="schema",severity="warning"} 0' in lines


def test_fresh_process_reads_an_empty_book(
    cli: Callable[..., CliResult], database: Path, db_fingerprint: Callable[[Path], str]
) -> None:
    report = cli("data", "health").payload
    before = db_fingerprint(database)
    lines = _scrape(database)
    assert db_fingerprint(database) == before
    for name in ("healthy", "health_check_ok", "schema_version", "open_declarations", "expiring_bonds"):
        assert lines.count(f"# TYPE dutyloom_{name} gauge") == 1
    assert "dutyloom_healthy 1" in lines
    assert f"dutyloom_schema_version {migrations.latest_version()}" in lines
    assert "dutyloom_open_declarations 0" in lines
    assert "dutyloom_expiring_bonds 0" in lines
    checks = [line for line in lines if line.startswith("dutyloom_health_check_ok{")]
    assert checks == [
        f'dutyloom_health_check_ok{{check="{row["check"]}",severity="{row["severity"]}"}} '
        f"{int(row['severity'] == 'ok')}"
        for row in report["rows"]
    ]
    assert 'dutyloom_health_check_ok{check="backup",severity="warning"} 0' in lines


def test_fresh_process_reads_open_work(
    pinned: object,
    lodged: dict[str, str],
    cli: Callable[..., CliResult],
    database: Path,
    db_fingerprint: Callable[[Path], str],
) -> None:
    bond = cli(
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
    assert bond.code == 0
    before = db_fingerprint(database)
    lines = _scrape(database)
    assert db_fingerprint(database) == before
    assert "dutyloom_healthy 1" in lines
    assert "dutyloom_open_declarations 1" in lines
    assert "dutyloom_expiring_bonds 1" in lines
    assert 'dutyloom_health_check_ok{check="bonds",severity="warning"} 0' in lines
