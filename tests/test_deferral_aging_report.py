"""Deferral aging: bond room that was drawn and never released."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(cli: Callable[..., CliResult], *, reference: str = "BND-1", limit: str = "5000") -> None:
    valid_until = (datetime.now(tz=UTC) + timedelta(days=200)).isoformat()
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        reference,
        "--kind",
        "surety",
        "--limit",
        limit,
        "--valid-until",
        valid_until,
    )
    assert added.code == 0, added.text


class TestDeferralAging:
    def test_no_draws_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "deferral-aging"))
        assert payload["rows"] == []
        assert payload["held"] == "$0.00"
        assert payload["draws"] == 0

    def test_a_fresh_draw_lands_in_the_first_bucket(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert cli("bond", "defer", "--bond", "BND-1", "--declaration", "DECL-1", "--amount", "300").code == 0
        payload = _json(cli("report", "deferral-aging"))
        row = payload["rows"][0]
        assert row["bond"] == "BND-1"
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["amount"] == "$300.00"
        assert row["bucket"] == "0-30"
        assert payload["held"] == "$300.00"

    def test_the_buckets_are_all_listed(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _bond(cli)
        assert cli("bond", "defer", "--bond", "BND-1", "--declaration", "DECL-1", "--amount", "300").code == 0
        payload = _json(cli("report", "deferral-aging"))
        labels = [bucket["bucket"] for bucket in payload["buckets"]]
        assert labels == ["0-30", "31-60", "61-90", "90+"]
        assert payload["buckets"][0]["draws"] == 1
        assert payload["buckets"][0]["amount"] == "$300.00"

    def test_a_settled_draw_leaves_the_report(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert cli("bond", "defer", "--bond", "BND-1", "--declaration", "DECL-1", "--amount", "300").code == 0
        assert cli("bond", "settle", "--bond", "BND-1", "--amount", "300").code == 0
        payload = _json(cli("report", "deferral-aging"))
        assert payload["rows"] == []
        assert payload["held"] == "$0.00"

    def test_two_draws_add_up(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _bond(cli)
        assert cli("bond", "defer", "--bond", "BND-1", "--declaration", "DECL-1", "--amount", "300").code == 0
        assert cli("bond", "defer", "--bond", "BND-1", "--declaration", "DECL-1", "--amount", "200").code == 0
        payload = _json(cli("report", "deferral-aging"))
        assert payload["draws"] == 2
        assert payload["held"] == "$500.00"

    def test_a_voided_declaration_releases_its_room(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert cli("bond", "defer", "--bond", "BND-1", "--declaration", "DECL-1", "--amount", "300").code == 0
        voided = cli("declaration", "void", "--declaration", "DECL-1", "--reason", "raised in error")
        assert voided.code == 0, voided.text
        assert _json(cli("report", "deferral-aging"))["held"] == "$0.00"
