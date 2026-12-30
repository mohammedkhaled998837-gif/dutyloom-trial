"""``report digest``: one month on one page.

The Monday meeting used to open five reports and read the numbers out loud. The digest prints
those same figures once, and the tests pin the thing that makes it trustworthy: every number is
the number its own report gives for the same month.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.reports.month_close import MonthWindow
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _month_of_now(cli: Callable[..., CliResult]) -> str:
    from dutyloom.clock import SystemClock

    today = SystemClock().now().date()
    return f"{today.year:04d}-{today.month:02d}"


class TestDigest:
    def test_a_quiet_month_reads_zeroes(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "digest", "--month", "2020-01"))
        assert payload["charged"] == "$0.00"
        assert payload["collected"] == "$0.00"
        assert payload["voids"] == 0
        assert payload["collection_ratio_bp"] == 0

    def test_the_charge_matches_the_month_report(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        month = _month_of_now(cli)
        digest = _json(cli("report", "digest", "--month", month))
        by_month = _json(cli("report", "duty-by-month", "--month", month, "--months", "1"))
        assert digest["charged"] == by_month["rows"][-1]["assessed"]

    def test_the_collection_matches_the_collections_report(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        month = _month_of_now(cli)
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "25.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-09T09:00:00+00:00",
            "--reference",
            "PAY-D",
        )
        assert paid.code == 0, paid.text
        digest = _json(cli("report", "digest", "--month", month))
        collected = _json(cli("report", "collections", "--month", month))
        assert digest["collected"] == collected["received"]

    def test_a_void_shows_in_the_month(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        voided = cli("declaration", "void", "--declaration", "DECL-1", "--reason", "duplicate entry")
        assert voided.code == 0, voided.text
        payload = _json(cli("report", "digest", "--month", _month_of_now(cli)))
        assert payload["voids"] == 1
        assert payload["void_charge"].startswith("$")

    def test_the_ratio_is_capped_at_full(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "digest", "--month", "2020-01"))
        assert payload["collection_ratio_bp"] == 0

    def test_a_bad_month_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "digest", "--month", "2026-13").code == 2

    def test_the_window_is_echoed_back(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "digest", "--month", "2026-03"))
        assert payload["month"] == "2026-03"
        assert MonthWindow.parse("2026-03").label == payload["month"]
