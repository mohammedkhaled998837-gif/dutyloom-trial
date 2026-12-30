"""The bond book: what each facility covers, and how long it has left."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from dutyloom.reports import bonds
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(
    cli: Callable[..., CliResult],
    *,
    reference: str = "BND-1",
    days: int = 90,
    limit: str = "10000",
) -> None:
    until = (datetime.now(tz=UTC) + timedelta(days=days)).isoformat()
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
        until,
    )
    assert added.code == 0, added.text


class TestBondReportCommand:
    def test_no_bonds_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "bonds"))
        assert payload["count"] == 0
        assert payload["expiring"] == 0
        assert payload["available"] == "$0.00"
        assert payload["rows"] == []

    def test_a_bond_shows_its_limit_and_headroom(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        payload = _json(cli("report", "bonds"))
        row = payload["rows"][0]
        assert row["reference"] == "BND-1"
        assert row["trader"] == "ACME"
        assert row["kind"] == "surety"
        assert row["limit"] == "$10,000.00"
        assert row["used"] == "$0.00"
        assert row["available"] == "$10,000.00"
        assert row["status"] == bonds.ACTIVE
        assert payload["available"] == "$10,000.00"

    def test_a_bond_inside_the_window_is_expiring(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli, days=10)
        payload = _json(cli("report", "bonds"))
        assert payload["rows"][0]["status"] == bonds.EXPIRING
        assert payload["expiring"] == 1

    def test_a_narrow_window_makes_the_same_bond_active(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli, days=10)
        payload = _json(cli("report", "bonds", "--expiring-days", "5"))
        assert payload["rows"][0]["status"] == bonds.ACTIVE

    def test_the_soonest_expiry_comes_first(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli, reference="BND-LATE", days=300)
        _bond(cli, reference="BND-SOON", days=20)
        rows = _json(cli("report", "bonds"))["rows"]
        assert [row["reference"] for row in rows] == ["BND-SOON", "BND-LATE"]

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "bonds", "--trader", "NOPE").code == 2

    def test_a_negative_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "bonds", "--expiring-days", "-1").code == 2


class TestBondStatus:
    def _bond(self, days_left: int, state: str = "active") -> bonds.BondLine:
        from dutyloom.money import Money
        from dutyloom.spec.billing import Bond
        from dutyloom.spec.enums import BondKind, BondState

        now = datetime.now(tz=UTC)
        return Bond(
            id="bnd_1",
            trader_id="trd_1",
            reference="BND-1",
            kind=BondKind.SURETY,
            limit=Money(1_000_000),
            used=Money(250_000),
            valid_until=now + timedelta(days=days_left),
            state=BondState(state),
            created_at=now,
            updated_at=now,
        )

    def test_a_closed_bond_is_closed_whatever_the_date(self) -> None:
        bond = self._bond(400, state="closed")
        assert bonds.status_of(bond, datetime.now(tz=UTC).date()) == bonds.CLOSED

    def test_a_past_bond_is_expired(self) -> None:
        bond = self._bond(-1)
        assert bonds.status_of(bond, datetime.now(tz=UTC).date()) == bonds.EXPIRED

    def test_the_last_day_itself_is_expiring(self) -> None:
        bond = self._bond(0)
        assert bonds.status_of(bond, datetime.now(tz=UTC).date()) == bonds.EXPIRING

    def test_headroom_is_the_limit_less_what_is_drawn(self) -> None:
        bond = self._bond(100)
        line = bonds.BondLine(
            reference=bond.reference,
            trader="ACME",
            kind=bond.kind.value,
            limit=bond.limit,
            used=bond.used,
            valid_until=bond.valid_until,
            days_left=100,
            status=bonds.ACTIVE,
        )
        assert line.available.cents == 750_000
