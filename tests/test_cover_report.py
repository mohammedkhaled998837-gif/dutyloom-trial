"""``report cover``: how much of what is owed no facility stands behind.

A bond is what makes deferred duty a promise rather than a hope, and the capacity report only
asks whether a trader can lodge today. The tests pin the other question - of the money still
owed, how much sits behind an active facility - including the two answers that are easy to get
wrong: headroom is not a debt, and a lapsed bond is not headroom.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.reports import cover
from dutyloom.spec.billing import Bond
from dutyloom.spec.enums import BondKind, BondState
from tests.conftest import CliResult

NOW = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(
    limit_cents: int,
    used_cents: int = 0,
    state: BondState = BondState.ACTIVE,
    valid_until: datetime = datetime(2026, 12, 31, tzinfo=UTC),
) -> Bond:
    return Bond(
        id="BND-1",
        trader_id="TR-1",
        reference="BND-1",
        kind=BondKind.SURETY,
        limit=Money(limit_cents),
        used=Money(used_cents),
        valid_until=valid_until,
        state=state,
        created_at=NOW,
        updated_at=NOW,
    )


def _line(outstanding: int, headroom: int) -> cover.CoverLine:
    return cover.CoverLine(
        trader="ACME",
        name="Acme Imports Ltd",
        outstanding=Money(outstanding),
        headroom=Money(headroom),
        bonds=1,
        lapsed_bonds=0,
    )


class TestUncovered:
    def test_headroom_beyond_the_debt_leaves_nothing_uncovered(self) -> None:
        assert _line(1_000, 5_000).uncovered.cents == 0

    def test_debt_beyond_headroom_is_uncovered_by_the_difference(self) -> None:
        assert _line(5_000, 2_000).uncovered.cents == 3_000

    def test_no_bond_leaves_everything_uncovered(self) -> None:
        assert _line(4_000, 0).uncovered.cents == 4_000

    def test_the_cover_ratio_is_capped_at_full(self) -> None:
        assert _line(1_000, 5_000).cover_ratio_bp == 10_000

    def test_half_covered_is_five_thousand_basis_points(self) -> None:
        assert _line(4_000, 2_000).cover_ratio_bp == 5_000

    def test_nothing_owed_has_no_ratio(self) -> None:
        assert _line(0, 1_000).cover_ratio_bp == 0


class TestHeadroom:
    def test_an_active_bond_offers_its_remaining_limit(self) -> None:
        headroom, usable, lapsed = cover.headroom_of([_bond(10_000, 4_000)], NOW)
        assert headroom.cents == 6_000
        assert (usable, lapsed) == (1, 0)

    def test_a_lapsed_bond_offers_nothing_and_is_counted(self) -> None:
        headroom, usable, lapsed = cover.headroom_of([_bond(10_000, state=BondState.EXPIRED)], NOW)
        assert headroom.cents == 0
        assert (usable, lapsed) == (0, 1)

    def test_a_bond_past_its_date_is_not_usable(self) -> None:
        headroom, _, lapsed = cover.headroom_of(
            [_bond(10_000, valid_until=datetime(2026, 1, 1, tzinfo=UTC))], NOW
        )
        assert headroom.cents == 0
        assert lapsed == 1

    def test_two_facilities_add_up(self) -> None:
        headroom, usable, _ = cover.headroom_of([_bond(10_000), _bond(5_000)], NOW)
        assert headroom.cents == 15_000
        assert usable == 2

    def test_no_bonds_is_no_headroom(self) -> None:
        assert cover.headroom_of([], NOW) == (Money.zero(), 0, 0)


class TestCommand:
    def test_a_trader_owing_with_no_bond_is_fully_uncovered(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "cover"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["headroom"] == "$0.00"
        assert row["uncovered"] == row["outstanding"]
        assert row["cover_ratio_bp"] == 0

    def test_a_bond_covers_part_of_the_debt(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        added = cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BND-9",
            "--kind",
            "surety",
            "--limit",
            "100000",
            "--valid-until",
            "2026-12-31T00:00:00Z",
        )
        assert added.code == 0, added.text
        payload = _json(cli("report", "cover"))
        row = payload["rows"][0]
        assert row["headroom"] == "$100,000.00"
        assert row["cover_ratio_bp"] == 10_000
        assert row["uncovered"] == "$0.00"

    def test_a_trader_owing_nothing_is_left_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "cover"))
        assert payload["rows"] == []
        assert payload["uncovered"] == "$0.00"

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "cover", "--trader", "NOPE").code == 2

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "cover", "--limit", "0").code == 2
