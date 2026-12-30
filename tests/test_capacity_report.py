"""Whether a trader can lodge today: bond headroom, quota room and licence cover."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import capacity
from tests.conftest import CliResult


class TestCapacity:
    def test_no_bond_means_nothing_can_be_lodged(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        report = capacity.build(repos, now=datetime.now(tz=UTC))
        assert report.bonds == ()
        assert report.headroom.cents == 0
        assert report.lodge_ready is False

    def test_a_usable_bond_with_room_makes_lodging_possible(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        trader = repos.traders.find_by_code("ACME")
        assert trader is not None
        repos.billing.create_bond(
            trader.id,
            "B-READY",
            "surety",
            Money(250_000),
            datetime.now(tz=UTC) + timedelta(days=120),
        )
        report = capacity.build(repos, now=datetime.now(tz=UTC), trader_id=trader.id)
        assert report.lodge_ready is True
        assert report.headroom.cents == 250_000

    def test_an_expired_bond_is_listed_but_holds_no_headroom(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        trader = repos.traders.find_by_code("ACME")
        assert trader is not None
        repos.billing.create_bond(
            trader.id,
            "B-OLD",
            "surety",
            Money(100_000),
            datetime.now(tz=UTC) - timedelta(days=1),
        )
        report = capacity.build(repos, now=datetime.now(tz=UTC), trader_id=trader.id)
        assert len(report.bonds) == 1
        assert report.bonds[0].usable is False
        assert report.headroom.cents == 0
        assert report.lodge_ready is False

    def test_a_live_licence_reports_the_days_it_has_left(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        report = capacity.build(repos, now=datetime.now(tz=UTC))
        assert report.licences
        assert all(line.days_left >= 0 for line in report.licences)

    def test_an_expired_licence_is_not_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        later = datetime.now(tz=UTC) + timedelta(days=400)
        report = capacity.build(repos, now=later)
        assert report.licences == ()

    def test_the_command_answers_for_a_named_trader(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("report", "capacity", "--trader", "ACME")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["trader"] == "ACME"
        assert result.payload["lodge_ready"] is False

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("report", "capacity", "--trader", "NOPE")
        assert result.code != 0
