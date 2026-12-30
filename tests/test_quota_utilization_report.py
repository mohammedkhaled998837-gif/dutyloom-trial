"""``report quota-utilization``: what is left of each quota, and how long it has.

A quota is a reduced rate with a ceiling on it, and the ceiling is the part that fails at the
desk: the rate is quoted, the goods arrive, and the quota has nothing left to give. The tests
pin the state a declarant needs - exhausted, closing, running, or not open - and that a closed
quota reads as not open whatever its consumption.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from dutyloom.clock import UTC
from dutyloom.periods import DatePeriod
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.reports import quota_utilization
from dutyloom.spec.enums import QuotaState
from dutyloom.spec.programs import Quota
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quota(
    used: str = "0",
    limit: str = "10",
    period_end: date = date(2026, 12, 31),
    state: QuotaState = QuotaState.OPEN,
) -> Quota:
    return Quota(
        id="QTA-1",
        program_id=None,
        heading_id="HDG-1",
        period=DatePeriod(start=date(2026, 1, 1), end=period_end),
        limit_quantity=Quantity.parse(limit),
        used_quantity=Quantity.parse(used),
        in_quota_rate=Rate.parse("2%"),
        state=state,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _usage(percent: str, used: str = "0", limit: str = "10", **kwargs: Any) -> quota_utilization.QuotaUsage:
    return quota_utilization.QuotaUsage(
        quota=_quota(used=used, limit=limit, **kwargs),
        heading_code="8471.30",
        percent_used=Decimal(percent),
    )


class TestState:
    def test_a_fresh_quota_is_running(self) -> None:
        assert _usage("10.00").state == quota_utilization.RUNNING

    def test_a_quota_at_its_ceiling_is_exhausted(self) -> None:
        assert _usage("100.00", used="10").state == quota_utilization.EXHAUSTED

    def test_a_quota_nearly_used_is_closing(self) -> None:
        assert _usage("85.00", used="8.5").state == quota_utilization.CLOSING

    def test_a_closed_quota_reads_as_not_open(self) -> None:
        usage = _usage("100.00", used="10", state=QuotaState.CLOSED)
        assert usage.state == quota_utilization.UNOPENED


class TestCommand:
    def test_a_new_quota_is_listed_with_its_days_left(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        opened = cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "10",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        assert opened.code == 0, opened.text
        payload = _json(cli("report", "quota-utilization"))
        row = payload["rows"][0]
        assert row["percent_used"] == "0.00"
        assert row["state"] == quota_utilization.RUNNING
        assert row["days_left"] >= 0

    def test_the_totals_count_the_states(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "10",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        payload = _json(cli("report", "quota-utilization"))
        assert payload["quotas"] == 1
        assert payload["exhausted"] == 0
        assert payload["closing"] == 0

    def test_closing_only_drops_the_quotas_with_room(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "10",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        payload = _json(cli("report", "quota-utilization", "--closing-only"))
        assert payload["rows"] == []

    def test_nothing_open_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "quota-utilization"))
        assert payload["rows"] == []
        assert payload["quotas"] == 0
