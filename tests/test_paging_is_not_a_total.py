"""A page is for a screen, never for a figure somebody adds up.

The store used to cap every listing at a default and the reports summed what came back, so a
book larger than the cap reported less money than it held and nothing downstream could tell.
These tests hold the two halves of the fix: the cap is a paging concern, and a filter is part
of the query rather than something applied to a page.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.enums import PaymentMethod
from dutyloom.store.billing_repo import PaymentDraft
from dutyloom.store.sql import limit_tail
from tests.desk_day import desk_now


class TestLimitTail:
    """One place spells what "no cap" means, so no listing can invent its own."""

    def test_a_page_carries_its_limit_and_offset(self) -> None:
        assert limit_tail(25, 50) == ("LIMIT ? OFFSET ?", [25, 50])

    def test_no_limit_asks_for_no_tail(self) -> None:
        assert limit_tail(None) == ("", [])

    def test_no_limit_with_an_offset_still_asks_sqlite_for_every_row(self) -> None:
        # SQLite rejects a bare OFFSET, and -1 is how it says "no limit"; getting this wrong
        # turns an uncapped read into a syntax error at the first offset a caller passes.
        assert limit_tail(None, 10) == ("LIMIT -1 OFFSET ?", [10])


@pytest.fixture
def three_payments(seeded: dict[str, str], repos: Repos) -> list[str]:
    """Three payments where only the newest still holds money."""
    trader = repos.traders.require_by_code("ACME")
    ids: list[str] = []
    for index in range(3):
        payment = repos.billing.record_payment(
            PaymentDraft(
                trader_id=trader.id,
                amount=Money(100),
                method=PaymentMethod.TRANSFER,
                received_at=repos.session.clock.now(),
                reference=f"REF-{index}",
            )
        )
        ids.append(payment.id)
    # The two oldest are spent, so the queue has one row: the newest.
    repos.session.execute(
        "UPDATE payments SET reversed_at = ? WHERE id IN (?, ?)",
        (desk_now().isoformat(), ids[0], ids[1]),
    )
    return ids


class TestUnappliedQueue:
    def test_the_queue_filters_in_sql_not_after_the_cap(
        self, three_payments: list[str], repos: Repos
    ) -> None:
        # With the filter after the cap, a page of two spent payments looked like an empty
        # queue and a sweep left the money where it was.
        rows = repos.billing.unapplied_all(limit=2)
        assert [row["payment_id"] for row in rows] == [three_payments[2]]

    def test_the_trader_filter_is_part_of_the_query(self, three_payments: list[str], repos: Repos) -> None:
        rows = repos.billing.unapplied_all(trader_id="trd_nobody", limit=2)
        assert rows == []

    def test_the_whole_queue_is_read_when_no_cap_is_given(
        self, three_payments: list[str], repos: Repos
    ) -> None:
        assert len(repos.billing.unapplied_all()) == 1


class TestPaymentListing:
    def test_an_uncapped_listing_returns_more_than_one_page(
        self, seeded: dict[str, str], repos: Repos
    ) -> None:
        trader = repos.traders.require_by_code("ACME")
        for index in range(55):
            repos.billing.record_payment(
                PaymentDraft(
                    trader_id=trader.id,
                    amount=Money(100),
                    method=PaymentMethod.TRANSFER,
                    received_at=repos.session.clock.now(),
                    reference=f"BULK-{index}",
                )
            )
        page = repos.billing.payments(trader.id)
        whole = repos.billing.payments(trader.id, limit=None)
        assert len(page) == 50
        assert len(whole) == 55, "an uncapped listing returned a page"


class TestDuplicateReceiptCheck:
    """An import refuses a receipt the book already holds, wherever it sits in the book."""

    def test_a_receipt_older_than_a_page_is_still_found(self, seeded: dict[str, str], repos: Repos) -> None:
        trader = repos.traders.require_by_code("ACME")
        first_day = datetime(2026, 1, 5, 10, tzinfo=UTC)
        original = repos.billing.record_payment(
            PaymentDraft(
                trader_id=trader.id,
                amount=Money(500),
                method=PaymentMethod.TRANSFER,
                received_at=first_day,
                reference="BANK-1",
            )
        )
        # Sixty later receipts put the original past any default page of fifty.
        for index in range(60):
            repos.billing.record_payment(
                PaymentDraft(
                    trader_id=trader.id,
                    amount=Money(100 + index),
                    method=PaymentMethod.TRANSFER,
                    received_at=datetime(2026, 2, 1, 9, tzinfo=UTC),
                    reference=f"LATER-{index}",
                )
            )
        found = repos.billing.payment_on_day(
            trader.id,
            amount=Money(500),
            reference="BANK-1",
            day=date(2026, 1, 5),
            tz=UTC,
        )
        assert found is not None, "the duplicate check went blind past a page"
        assert found.id == original.id

    def test_a_different_day_is_a_different_receipt(self, seeded: dict[str, str], repos: Repos) -> None:
        trader = repos.traders.require_by_code("ACME")
        repos.billing.record_payment(
            PaymentDraft(
                trader_id=trader.id,
                amount=Money(500),
                method=PaymentMethod.TRANSFER,
                received_at=datetime(2026, 1, 5, 10, tzinfo=UTC),
                reference="BANK-1",
            )
        )
        assert (
            repos.billing.payment_on_day(
                trader.id,
                amount=Money(500),
                reference="BANK-1",
                day=date(2026, 1, 6),
                tz=UTC,
            )
            is None
        )


class TestImportRefusalNamesItsColumns:
    """A refused file says which columns the import reads, not only which it did not."""

    def test_an_unknown_column_is_named_with_the_accepted_ones(self, tmp_path: Path) -> None:
        from dutyloom.errors import DutyloomError
        from dutyloom.io.csv_io import read_rows

        path = tmp_path / "schedule.csv"
        path.write_text(
            "code,description,unit,basis,rate\n8471.30,Laptops,pcs,ad_valorem,8%\n",
            encoding="utf-8",
        )
        with pytest.raises(DutyloomError) as caught:
            read_rows(path, required=("code", "description"), optional=("ad_valorem_rate",))
        message = str(caught.value)
        assert "rate" in message
        assert "ad_valorem_rate" in message, "the refusal did not say what it does accept"
