"""Two commands that answer the same question answer it the same way.

Unapplied money and quota room each have a per-record view and a report. The desk works from one
and the client is told the other, so the two have to agree line for line.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestUnapplied:
    def test_the_report_names_the_payment_the_list_shows(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        assert (
            cli(
                "payment",
                "record",
                "--trader",
                "ACME",
                "--amount",
                "5.00",
                "--method",
                "transfer",
                "--received-at",
                "2026-03-05T10:00:00Z",
                "--no-allocate",
            ).code
            == 0
        )
        listed = cli("payment", "list", "--trader", "ACME").payload["rows"]
        unapplied = cli("report", "unapplied").payload
        assert _cents(listed[0]["unallocated"]) == 500
        assert _cents(unapplied["total"]) == 500
        assert [row["payment"] for row in unapplied["rows"]] == [listed[0]["id"]]


class TestQuotaRoom:
    def test_the_report_names_the_room_the_quota_shows(
        self, cli: Callable[..., CliResult], make: Factories, seeded: dict[str, str]
    ) -> None:
        quota = make.quota("8471.30", limit="10")
        shown = cli("quota", "show", "--quota", quota).payload["rows"][0]
        report = cli("report", "quota-utilization").payload
        assert report["rows"], report
        row = report["rows"][0]
        assert row["remaining_quantity"] == shown["remaining_quantity"]
        assert row["limit_quantity"] == shown["limit_quantity"]
        assert row["used_quantity"] == shown["used_quantity"]
