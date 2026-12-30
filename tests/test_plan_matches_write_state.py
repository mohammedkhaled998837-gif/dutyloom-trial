"""A move promised in a preview is the move the write makes, state for state.

The preview of a shipment arrival and of a dispute both say what the record will look like
afterwards. The written answer has to say the same thing.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def test_the_arrival_plan_names_the_state_it_writes(
    seeded: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    planned = cli("shipment", "arrive", "SHP-1", "--dry-run")
    written = cli("shipment", "arrive", "SHP-1")
    assert planned.code == 0
    assert written.code == 0
    assert planned.payload is not None
    assert written.payload is not None
    assert planned.payload["rows"][0]["status"] == written.payload["rows"][0]["status"]


def test_the_dispute_plan_names_the_reason_it_writes(
    lodged: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    argv = ("dispute", "open", "--declaration", "DECL-1", "--reason", "misclassified")
    planned = cli(*argv, "--dry-run")
    written = cli(*argv)
    assert planned.code == 0
    assert written.code == 0
    assert planned.payload is not None
    assert written.payload is not None
    assert planned.payload["rows"][0]["reason"] == written.payload["rows"][0]["reason"]
