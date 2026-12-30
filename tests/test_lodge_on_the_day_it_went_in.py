"""A lodgement belongs to the day the paperwork says, not the day it was typed up.

The desk keys in yesterday's declaration this morning. A lodgement stamped with the wall clock
moves the charge to the month of typing, and the month it belongs to then reports the money
collected against nothing - which is how a March file ended up in December's books.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from tests.conftest import CliResult


def _lodge(cli: Callable[..., CliResult], *, lodged_at: str | None) -> dict[str, Any]:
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
        "SHP-2601",
        "--trader",
        "NILDELTA",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        "2026-03-15T09:00:00Z",
    )
    cli("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-2601", "--currency", "EUR")
    cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-1",
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "10",
        "--unit-price",
        "1000",
        "--origin",
        "DE",
    )
    args = ["declaration", "lodge", "--declaration", "DECL-1"]
    if lodged_at is not None:
        args += ["--lodged-at", lodged_at]
    result = cli(*args)
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestTheDayItWentIn:
    def test_the_lodgement_and_the_charge_carry_the_same_instant(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _lodge(cli, lodged_at="2026-03-15T10:00:00Z")
        declaration = payload["declaration"]
        assessment = payload["assessment"]
        assert declaration["lodged_at"] == "2026-03-15T10:00:00+00:00"
        assert assessment["created_at"] == "2026-03-15T10:00:00+00:00"

    def test_the_month_it_belongs_to_reports_the_charge(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DUTYLOOM_NOW", "2026-03-16T10:00:00Z")
        _lodge(cli, lodged_at="2026-03-15T10:00:00Z")
        payload = cli("report", "month-close", "--month", "2026-03").payload
        assert payload is not None
        assessed = payload["assessed"]
        assert assessed["count"] == 1, payload
        assert assessed["total"] == "$880.00", payload

    def test_without_the_flag_the_lodgement_is_stamped_now(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _lodge(cli, lodged_at=None)
        declaration = payload["declaration"]
        assert declaration["lodged_at"] is not None


class TestTheChargeSaysWhatItLeftOut:
    """A zero tax rate is the law or a missing setting, and the charge looks the same either way."""

    def test_a_lodge_with_no_tax_rate_says_so_in_its_notices(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _lodge(cli, lodged_at="2026-03-15T10:00:00Z")
        notices = payload["notices"]
        assert any("no tax rate is set" in notice for notice in notices), notices

    def test_a_configured_rate_leaves_the_notice_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-tax-rate", "14%")
        payload = _lodge(cli, lodged_at="2026-03-15T10:00:00Z")
        notices = payload["notices"]
        assert not any("no tax rate is set" in notice for notice in notices), notices


class TestTheQuotaIsReadOnTheDayOfThePaperwork:
    """Defect 17: the quota and the preference program were read on the desk's clock.

    A March lodgement typed up in December priced its lines against December's quota window, so
    the free room was reported exhausted, the goods were charged at the full rate, and March's
    quota was left unused - the opposite of what the file was lodged under.
    """

    def _quota_open_for_january(self, cli: Callable[..., CliResult]) -> str:
        opened = cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "50000",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-01-31",
        )
        assert opened.code == 0, opened.text
        assert opened.payload is not None
        return str(opened.payload["quota"])

    def test_a_january_lodgement_spends_januarys_quota(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], pinned: object
    ) -> None:
        _quota = self._quota_open_for_january(cli)
        _lodge(cli, lodged_at="2026-01-15T10:00:00Z")
        shown = cli("declaration", "show", "--declaration", "DECL-1").payload
        assert shown is not None
        line = shown["rows"][0]["assessment_lines"][0]
        assert line["quota_id"] == _quota, line
        assert line["rate"] == "2%", line

    def test_the_charge_is_the_quota_rate_not_the_full_rate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], pinned: object
    ) -> None:
        """Two percent of the customs value, where the full rate would be eight.

        The same goods lodged without the quota's room are charged $880.00; the quota is what
        makes the difference, so the number is the check.
        """
        self._quota_open_for_january(cli)
        payload = _lodge(cli, lodged_at="2026-01-15T10:00:00Z")
        assert payload["assessment"]["duty"] == "$220.00", payload["assessment"]
