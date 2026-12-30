"""The counter registry and its Prometheus rendering."""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.metrics import Metrics, _escape_label, _metric_name
from tests.conftest import CliResult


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
