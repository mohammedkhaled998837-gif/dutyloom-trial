"""Voided declarations, their reasons, and the duty that left the book with them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.reports import voids
from dutyloom.spec.declarations import DeclarationDraft
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestVoidsCommand:
    def test_nothing_voided_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "voids"))
        assert payload["count"] == 0
        assert payload["charge"] == "$0.00"
        assert payload["reasons"] == []
        assert payload["voids"] == []

    def test_a_void_shows_with_its_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "duplicate entry").code == 0
        payload = _json(cli("report", "voids"))
        row = payload["voids"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["reason"] == "duplicate entry"
        assert row["charge"] == lodged["total"]
        assert payload["count"] == 1
        assert payload["reasons"][0]["reason"] == "duplicate entry"

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "voids", "--trader", "NOPE").code == 2

    def test_the_limit_has_to_be_positive(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "voids", "--limit", "0").code == 2


class TestVoidsGrouping:
    def test_the_same_reason_groups_together(self, lodged: dict[str, str], repos: Repos) -> None:
        first = repos.declarations.find_by_number("DECL-1")
        assert first is not None
        repos.declarations.update_state(first.id, DeclarationState.VOID, void_reason="duplicate entry")
        second = repos.declarations.create(
            DeclarationDraft(
                number="DECL-2",
                shipment_id=first.shipment_id,
                trader_id=first.trader_id,
                currency="EUR",
                fx_rate_micro=1_100_000,
            )
        )
        repos.declarations.update_state(second.id, DeclarationState.VOID, void_reason="duplicate entry")
        report = voids.build(repos)
        assert report.count == 2
        assert len(report.reasons) == 1
        assert report.reasons[0].count == 2
        assert report.reasons[0].reason == "duplicate entry"

    def test_a_void_without_a_reason_is_still_listed(self, lodged: dict[str, str], repos: Repos) -> None:
        first = repos.declarations.find_by_number("DECL-1")
        assert first is not None
        repos.declarations.update_state(first.id, DeclarationState.VOID)
        report = voids.build(repos)
        assert report.count == 1
        assert report.lines[0].reason == voids.UNSTATED
        assert report.reasons[0].reason == voids.UNSTATED

    def test_the_biggest_charge_comes_first(self, lodged: dict[str, str], repos: Repos) -> None:
        first = repos.declarations.find_by_number("DECL-1")
        assert first is not None
        repos.declarations.update_state(first.id, DeclarationState.VOID, void_reason="late")
        small = repos.declarations.create(
            DeclarationDraft(
                number="DECL-2",
                shipment_id=first.shipment_id,
                trader_id=first.trader_id,
                currency="EUR",
                fx_rate_micro=1_100_000,
            )
        )
        repos.declarations.update_state(small.id, DeclarationState.VOID, void_reason="early")
        report = voids.build(repos)
        assert report.lines[0].declaration == "DECL-1"
        assert report.charge.format(symbol="$") == lodged["total"]

    def test_the_limit_trims_the_lines_but_not_the_reasons(
        self, lodged: dict[str, str], repos: Repos
    ) -> None:
        first = repos.declarations.find_by_number("DECL-1")
        assert first is not None
        repos.declarations.update_state(first.id, DeclarationState.VOID, void_reason="late")
        second = repos.declarations.create(
            DeclarationDraft(
                number="DECL-2",
                shipment_id=first.shipment_id,
                trader_id=first.trader_id,
                currency="EUR",
                fx_rate_micro=1_100_000,
            )
        )
        repos.declarations.update_state(second.id, DeclarationState.VOID, void_reason="early")
        report = voids.build(repos, limit=1)
        assert report.count == 1
        assert len(report.reasons) == 2

    def test_the_age_of_a_void_is_counted(
        self, lodged: dict[str, str], repos: Repos, later: Callable[[int], None]
    ) -> None:
        first = repos.declarations.find_by_number("DECL-1")
        assert first is not None
        repos.declarations.update_state(first.id, DeclarationState.VOID, void_reason="late")
        later(9)
        report = voids.build(repos)
        assert report.lines[0].days_ago == 9


class TestReasonFold:
    def test_case_and_spacing_are_folded(self, lodged: dict[str, str], repos: Repos) -> None:
        first = repos.declarations.all(DeclarationFilter(limit=1))[0]
        repos.declarations.update_state(first.id, DeclarationState.VOID, void_reason="Duplicate  Entry")
        report = voids.build(repos)
        assert report.reasons[0].count == 1
        assert report.reasons[0].reason == "Duplicate Entry"

    def test_a_void_with_no_reason_keeps_its_own_row(self, lodged: dict[str, str], repos: Repos) -> None:
        first = repos.declarations.all(DeclarationFilter(limit=1))[0]
        repos.declarations.update_state(first.id, DeclarationState.VOID, void_reason=None)
        report = voids.build(repos)
        assert report.reasons[0].reason == "not stated"
