"""A declaration sitting too long is one question with one answer.

The action list and the exceptions list both chase a declaration that reached a state and stopped
moving. Each had its own horizon, its own state list and its own comparison, and they disagreed
about the calendar: the action list counted desk days, the exceptions list subtracted the horizon
from the instant it was handed. `domain.staleness` answers it once.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from dutyloom.clock import UTC, day_of
from dutyloom.domain.staleness import CHASED_STATES, STALE_DECLARATION_DAYS
from dutyloom.spec.enums import DeclarationState
from tests.conftest import CliResult


class TestTheRule:
    def test_the_chased_states_are_lodged_assessed_and_paid(self) -> None:
        assert CHASED_STATES == (
            DeclarationState.LODGED,
            DeclarationState.ASSESSED,
            DeclarationState.PAID,
        )

    def test_the_horizon_is_a_day_count(self) -> None:
        assert STALE_DECLARATION_DAYS == 14

    def test_a_late_evening_lodgement_is_a_day_old_next_morning(self) -> None:
        cairo = ZoneInfo("Africa/Cairo")
        lodged = datetime(2026, 3, 2, 20, 0, tzinfo=UTC)
        tomorrow = datetime(2026, 3, 3, 6, 0, tzinfo=UTC)
        assert (day_of(tomorrow, cairo) - day_of(lodged, cairo)).days == 1


class TestEveryReport:
    def test_the_action_list_and_the_exceptions_list_agree(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        actions = cli("report", "actions").payload
        exceptions = cli("report", "exceptions").payload
        action_refs = {row["reference"] for row in actions["rows"] if row["kind"].startswith("declaration_")}
        exception_refs = {
            row["reference"] for row in exceptions["rows"] if row["kind"].startswith("declaration_")
        }
        assert action_refs == exception_refs
