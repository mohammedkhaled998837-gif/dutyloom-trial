"""How one declaration got where it is.

The state on a declaration says where it is, not how it got there. The audit trail
beside the assessment versions answers the question a trader asks when they dispute
a figure.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestHistory:
    def test_a_lodged_declaration_reads_its_state(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "history", "DECL-1"))
        assert payload["declaration"] == "DECL-1"
        assert payload["state"] == "assessed"
        assert payload["trader"] == "ACME"

    def test_the_assessment_version_is_listed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "history", "DECL-1"))
        versions = payload["versions"]
        assert len(versions) == 1
        assert versions[0]["version"] == 1
        assert versions[0]["total"] == lodged["total"]

    def test_the_events_are_in_order(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("declaration", "history", "DECL-1"))
        events = payload["events"]
        times = [event["at"] for event in events]
        assert times == sorted(times)
        assert payload["event_count"] == len(events)

    def test_a_hold_shows_in_the_events(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert (
            cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "documents missing").code == 0
        )
        payload = _json(cli("declaration", "history", "DECL-1"))
        assert payload["state"] == "on_hold"
        assert payload["events"]

    def test_an_amendment_adds_a_version(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "price corrected").code == 0
        assert _json(cli("declaration", "history", "DECL-1"))["state"] == "amended"
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
        payload = _json(cli("declaration", "history", "DECL-1"))
        assert len(payload["versions"]) == 2

    def test_the_limit_caps_the_events(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("declaration", "history", "DECL-1", "--limit", "1"))
        assert len(payload["events"]) == 1

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "history", "NOPE").code != 0
