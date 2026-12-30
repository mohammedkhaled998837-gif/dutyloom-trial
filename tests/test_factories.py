"""The factories build what a test needs, and say so when they cannot.

They exist so a test reads as the case it is about instead of the six commands it takes to reach
one. Each one asserts the command it ran succeeded, because a factory that quietly built nothing
turns a failing test into a confusing one.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tests.conftest import CliResult
from tests.factories import Factories


class TestFactories:
    def test_a_trader_is_ready_to_declare(self, make: Factories, cli: Callable[..., CliResult]) -> None:
        code = make.trader("FAC-1")
        assert cli("trader", "show", code).code == 0

    def test_a_shipment_belongs_to_its_trader(self, make: Factories, cli: Callable[..., CliResult]) -> None:
        code = make.trader("FAC-2")
        reference = make.shipment(trader=code)
        payload = cli("shipment", "show", reference).payload
        assert payload is not None
        assert payload["rows"][0]["trader_id"]

    def test_a_declaration_carries_its_header(self, make: Factories, cli: Callable[..., CliResult]) -> None:
        number = make.declaration(freight="100", insurance="20")
        shown = cli("declaration", "show", "--declaration", number).payload["rows"][0]
        assert shown["currency"] == "EUR"
        assert shown["freight"] == "EUR 100.00"

    def test_a_line_lands_on_the_declaration(self, make: Factories, cli: Callable[..., CliResult]) -> None:
        number = make.declaration()
        make.line(number, quantity="3", unit_price="10")
        shown = cli("declaration", "show", "--declaration", number).payload["rows"][0]
        assert len(shown["lines"]) == 1

    def test_a_lodged_declaration_is_assessed(self, make: Factories, cli: Callable[..., CliResult]) -> None:
        number = make.lodged()
        shown = cli("declaration", "summary", number).payload
        assert shown is not None
        assert shown["state"] == "assessed"

    def test_a_lodged_declaration_can_stop_before_the_assessment(
        self, make: Factories, cli: Callable[..., CliResult]
    ) -> None:
        number = make.lodged(assess=False)
        shown = cli("declaration", "summary", number).payload
        assert shown is not None
        assert shown["state"] == "lodged"

    def test_a_payment_holds_its_money_unless_asked(
        self, make: Factories, cli: Callable[..., CliResult]
    ) -> None:
        payment = make.payment(amount="250.00")
        shown = cli("payment", "show", "--payment", payment).payload
        assert shown is not None
        assert shown["rows"][0]["unallocated"] == "$250.00"

    def test_a_payment_can_settle_the_oldest_charge(
        self, make: Factories, cli: Callable[..., CliResult]
    ) -> None:
        number = make.lodged()
        make.payment(amount="1000.00", allocate=True)
        shown = cli("declaration", "summary", number).payload
        assert shown is not None
        assert shown["state"] == "paid"

    def test_a_bond_is_a_facility(self, make: Factories, cli: Callable[..., CliResult]) -> None:
        reference = make.bond(limit="500")
        payload = cli("bond", "show", reference).payload
        assert payload is not None
        assert payload["rows"][0]["limit"] == "$500.00"

    def test_a_quota_is_open_for_its_heading(self, make: Factories, cli: Callable[..., CliResult]) -> None:
        quota = make.quota("8471.30")
        assert cli("quota", "show", "--quota", quota).code == 0

    def test_a_factory_that_cannot_build_says_so(
        self, make: Factories, cli: Callable[..., CliResult]
    ) -> None:
        with pytest.raises(AssertionError) as caught:
            make.trader("ACME")  # the code is already taken by the seeded world
        assert "trader add" in str(caught.value)


class TestTheNewFactories:
    """A licence and a document, so a test does not spell the flags out again."""

    def test_a_licence_comes_back_by_reference(self, make: Factories) -> None:
        reference = make.licence()
        assert reference.startswith("LIC-X")
        listed = make.cli("licence", "list").payload
        assert any(row["reference"] == reference for row in listed["rows"])

    def test_a_licence_takes_its_own_reference(self, make: Factories) -> None:
        assert make.licence(reference="LIC-MINE") == "LIC-MINE"

    def test_a_document_is_filed_against_a_declaration(self, make: Factories) -> None:
        number = make.declaration()
        reference = make.document(number, kind="invoice")
        filed = make.cli("declaration", "documents", number).payload
        assert any(row["reference"] == reference for row in filed["rows"])

    def test_a_document_carries_the_day_it_was_issued(self, make: Factories) -> None:
        number = make.declaration()
        reference = make.document(number, kind="certificate", issued="2026-03-01")
        filed = make.cli("declaration", "documents", number).payload
        row = next(row for row in filed["rows"] if row["reference"] == reference)
        assert row["issued_on"] == "2026-03-01"
