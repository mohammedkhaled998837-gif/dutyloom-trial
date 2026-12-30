"""The counter registry: it only moves forward and it reports plain data."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.metrics import METRICS, Metrics
from tests.conftest import CliResult


class TestMetrics:
    def test_counts_by_name(self) -> None:
        metrics = Metrics()
        metrics.record("lodged")
        metrics.record("lodged")
        assert metrics.value_of("lodged") == 2

    def test_labels_are_part_of_the_key(self) -> None:
        metrics = Metrics()
        metrics.record("failed", code="not_found")
        metrics.record("failed", code="licence_required")
        assert metrics.value_of("failed", code="not_found") == 1
        assert metrics.total("failed") == 2

    def test_negative_values_are_refused(self) -> None:
        with pytest.raises(ValueError, match="forward"):
            Metrics().record("x", value=-1)

    def test_snapshot_is_sorted_and_plain(self) -> None:
        metrics = Metrics()
        metrics.record("b", kind="two")
        metrics.record("a", kind="one")
        assert [row["name"] for row in metrics.snapshot()] == ["a", "b"]
        assert metrics.snapshot()[0]["labels"] == {"kind": "one"}

    def test_reset_clears(self) -> None:
        metrics = Metrics()
        metrics.record("x")
        metrics.reset()
        assert metrics.snapshot() == []

    def test_unknown_counter_is_zero(self) -> None:
        assert Metrics().value_of("never") == 0


def test_the_cli_records_completed_commands(cli: Callable[..., CliResult], database: object) -> None:
    METRICS.reset()
    cli("config", "show")
    assert METRICS.total("command.completed") == 1


def test_the_cli_records_failures_with_their_code(cli: Callable[..., CliResult], database: object) -> None:
    METRICS.reset()
    cli("trader", "show", "NOPE")
    assert METRICS.total("command.failed") == 1


def test_health_reports_the_metrics_snapshot(cli: Callable[..., CliResult], database: object) -> None:
    METRICS.reset()
    payload = cli("data", "health").payload
    assert payload is not None
    assert isinstance(payload["metrics"], list)
