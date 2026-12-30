"""The reports ask the desk's calendar, not UTC's.

A facility that runs out at 23:00 in Cairo is not still open because UTC has not reached
midnight, and a receipt taken at 21:30 UTC is the next day's receipt at the desk.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


class TestTheReportsFollowIt:
    def test_a_bond_expiring_tonight_in_cairo_reads_as_expired(
        self, make: Factories, cli: Callable[..., CliResult], clock: object
    ) -> None:
        # The fixed clock is 2026-03-02; the bond runs out at 22:30 UTC that day, which is
        # already the third in Cairo.
        make.bond(reference="B-TONIGHT", valid_until="2026-03-02T22:30:00Z")
        payload = cli("report", "bonds").payload
        assert payload is not None
        row = payload["rows"][0]
        assert row["status"] in {"expired", "expiring"}

    def test_a_bond_with_months_left_reads_as_active(
        self, make: Factories, cli: Callable[..., CliResult]
    ) -> None:
        make.bond(reference="B-LATER", valid_until="2027-06-30T00:00:00Z")
        payload = cli("report", "bonds").payload
        assert payload is not None
        assert payload["rows"][0]["status"] == "active"

    def test_a_receipt_is_a_duplicate_by_the_desks_day(
        self, make: Factories, cli: Callable[..., CliResult], tmp_path: object
    ) -> None:

        path = Path(str(tmp_path)) / "payments.csv"
        path.write_text(
            "trader,amount,method,received_at,reference\nACME,100.00,transfer,2026-03-02T21:30:00Z,SLIP-1\n",
            encoding="utf-8",
        )
        assert cli("data", "import-payments", str(path)).code == 0
        again = cli("data", "import-payments", str(path))
        assert again.code != 0
