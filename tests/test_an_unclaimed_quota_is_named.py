"""A line that paid the full rate beside a quota it could have claimed says so.

The quota is the difference between the reduced rate and the full one. Nothing refused the
lodgement - the quota was simply not claimed - so the charge carried more than it had to and the
desk had no way to learn it from the answer.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _world(cli: Callable[..., CliResult]) -> None:
    """A heading, a trader and a consignment, without the suite's shared seed."""
    cli("fx", "record", "--currency", "EUR", "--rate", "1.10", "--effective-from", "2026-01-01T00:00:00Z")
    cli(
        "tariff",
        "add",
        "--code",
        "8471.30",
        "--description",
        "Portable computers",
        "--unit",
        "pcs",
        "--basis",
        "ad_valorem",
        "--ad-valorem",
        "8%",
    )
    cli("trader", "add", "--code", "NILDELTA", "--name", "Nile Delta Trading")
    cli(
        "shipment",
        "add",
        "--reference",
        "SHP-Q",
        "--trader",
        "NILDELTA",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        "2026-03-01T09:00:00Z",
    )


def _quota_and_line(cli: Callable[..., CliResult]) -> dict[str, Any]:
    _world(cli)
    opened = cli(
        "quota",
        "open",
        "--heading",
        "8471.30",
        "--limit",
        "100",
        "--rate",
        "2%",
        "--from",
        "2026-03-01",
        "--to",
        "2026-03-31",
    )
    assert opened.code == 0, opened.text
    made = cli("declaration", "create", "--number", "DECL-Q", "--shipment", "SHP-Q", "--currency", "EUR")
    assert made.code == 0, made.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-Q",
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "150",
        "--unit-price",
        "1000",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    lodged = cli("declaration", "lodge", "--declaration", "DECL-Q", "--lodged-at", "2026-03-05T10:00:00Z")
    assert lodged.code == 0, lodged.text
    assert lodged.payload is not None
    return lodged.payload


class TestAnUnclaimedQuota:
    def test_the_lodgement_says_the_quota_was_not_claimed(
        self, pinned: object, cli: Callable[..., CliResult]
    ) -> None:
        payload = _quota_and_line(cli)
        notices = " ".join(payload["notices"])
        assert "inside quota" in notices, notices
        assert "full rate" in notices, notices

    def test_the_notice_names_the_heading_and_what_is_left(
        self, pinned: object, cli: Callable[..., CliResult]
    ) -> None:
        payload = _quota_and_line(cli)
        notices = " ".join(payload["notices"])
        assert "line 1" in notices, notices
        assert "50" in notices, notices


class TestTheUtilizationListing:
    def test_a_cut_listing_says_how_many_it_is_showing(
        self, pinned: object, cli: Callable[..., CliResult]
    ) -> None:
        _world(cli)
        for index in range(3):
            opened = cli(
                "quota",
                "open",
                "--heading",
                "8471.30",
                "--limit",
                str(100 + index),
                "--rate",
                "2%",
                "--from",
                "2026-03-01",
                "--to",
                "2026-03-31",
            )
            assert opened.code == 0, opened.text
        payload = cli("report", "quota-utilization", "--limit", "2").payload
        assert payload is not None
        assert payload["rows_shown"] == 2, payload
        assert payload["rows_total"] == 3, payload
