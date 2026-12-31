"""Database health gauges and process-local command counters.

Each Prometheus scrape reads the selected ledger. Counters describe only work
observed in this Python process and disappear when it exits.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from dutyloom.domain.health import HealthReport


@dataclass
class Metrics:
    """A thread-safe set of counters keyed by name and labels."""

    _counters: dict[tuple[str, tuple[tuple[str, str], ...]], int] = field(
        default_factory=lambda: defaultdict(int)
    )
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def record(self, name: str, *, value: int = 1, **labels: str) -> None:
        """Add to one counter, creating it on first use."""
        if value < 0:
            raise ValueError("counters only move forward")
        key = (name, tuple(sorted((str(k), str(v)) for k, v in labels.items())))
        with self._lock:
            self._counters[key] += value

    def value_of(self, name: str, **labels: str) -> int:
        key = (name, tuple(sorted((str(k), str(v)) for k, v in labels.items())))
        with self._lock:
            return self._counters.get(key, 0)

    def snapshot(self) -> list[dict[str, Any]]:
        """Every counter as plain data, sorted for a stable report."""
        with self._lock:
            items = sorted(self._counters.items())
        return [{"name": name, "labels": dict(labels), "value": value} for (name, labels), value in items]

    def total(self, name: str) -> int:
        """Sum every labelled series of one counter."""
        with self._lock:
            return sum(value for (key, _), value in self._counters.items() if key == name)

    def exposition(self, *, prefix: str = "dutyloom") -> str:
        """Render only the counters observed by this registry."""
        lines: list[str] = []
        declared: set[str] = set()
        for name, labels, value in (
            (entry["name"], entry["labels"], entry["value"]) for entry in self.snapshot()
        ):
            metric = _metric_name(prefix, name)
            rendered = ",".join(
                f'{key}="{_escape_label(str(label))}"' for key, label in sorted(labels.items())
            )
            series = f"{metric}{{{rendered}}}" if rendered else metric
            if metric not in declared:
                lines.append(f"# TYPE {metric} counter")
                declared.add(metric)
            lines.append(f"{series} {value}")
        return "\n".join(lines) + ("\n" if lines else "")

    def reset(self) -> None:
        with self._lock:
            self._counters.clear()


def _metric_name(prefix: str, name: str) -> str:
    """Fold a dotted counter name into a valid Prometheus metric name."""
    folded = "".join(char if char.isalnum() else "_" for char in name).strip("_")
    return f"{prefix}_{folded}" if prefix else folded


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def health_exposition(report: HealthReport) -> str:
    """Render one sample per health finding without exposing free-text details."""
    lines = [
        "# TYPE dutyloom_healthy gauge",
        f"dutyloom_healthy {int(report.healthy)}",
        "# TYPE dutyloom_health_check_ok gauge",
    ]
    for finding in report.findings:
        check = _escape_label(finding.check)
        severity = _escape_label(finding.severity)
        lines.append(
            f'dutyloom_health_check_ok{{check="{check}",severity="{severity}"}} '
            f"{int(finding.severity == 'ok')}"
        )
    for name, value in (
        ("schema_version", report.schema_version),
        ("open_declarations", report.open_declarations),
        ("expiring_bonds", report.expiring_bonds),
    ):
        if value is not None:
            lines.extend((f"# TYPE dutyloom_{name} gauge", f"dutyloom_{name} {value}"))
    return "\n".join(lines) + "\n"


METRICS = Metrics()
