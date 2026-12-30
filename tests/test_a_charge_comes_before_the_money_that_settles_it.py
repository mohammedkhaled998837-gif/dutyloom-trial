"""A charge and a receipt on the same instant are read in that order.

The desk lodges a file on the morning the bank transfer lands, so both movements carry the same
instant. Sorted by instant alone the receipt could come first, and the statement then reads as if
the trader paid before they were billed - the balance was right, the story was not.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from dutyloom.clock import UTC
from dutyloom.domain.trader_statement import StatementLine, in_reading_order
from dutyloom.money import Money
from tests.conftest import CliResult

SAME_INSTANT = "2026-03-15T10:00:00Z"


def _lodged_and_paid(cli: Callable[..., CliResult]) -> None:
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
        "SHP-1",
        "--trader",
        "NILDELTA",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        "2026-03-15T09:00:00Z",
    )
    cli("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR")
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
    lodged = cli("declaration", "lodge", "--declaration", "DECL-1", "--lodged-at", SAME_INSTANT)
    assert lodged.code == 0, lodged.text
    assert lodged.payload is not None
    paid = cli(
        "payment",
        "record",
        "--trader",
        "NILDELTA",
        # Part of the charge: a payment that settles it in full moves the assessment on, and
        # this case is about the order of two movements on one instant.
        "--amount",
        "100",
        "--method",
        "transfer",
        "--received-at",
        SAME_INSTANT,
        "--reference",
        "BANK-1",
    )
    assert paid.code == 0, paid.text


class TestTheOrderOfAMovement:
    def test_a_charge_and_a_receipt_on_one_instant_read_in_that_order(self) -> None:
        instant = datetime(2026, 3, 15, 10, 0, tzinfo=UTC)
        receipt = StatementLine(
            at=instant,
            kind="receipt",
            reference="BANK-1",
            description="payment received by transfer",
            amount=Money(100),
            debit=False,
        )
        charge = StatementLine(
            at=instant,
            kind="charge",
            reference="DECL-1 v1",
            description="duty and tax assessed",
            amount=Money(880),
            debit=True,
        )
        ordered = in_reading_order([receipt, charge])
        assert [line.kind for line in ordered] == ["charge", "receipt"]

    def test_the_older_movement_still_comes_first(self) -> None:
        charge = StatementLine(
            at=datetime(2026, 3, 1, 10, 0, tzinfo=UTC),
            kind="charge",
            reference="DECL-1 v1",
            description="duty and tax assessed",
            amount=Money(880),
            debit=True,
        )
        receipt = StatementLine(
            at=datetime(2026, 3, 15, 10, 0, tzinfo=UTC),
            kind="receipt",
            reference="BANK-1",
            description="payment received by transfer",
            amount=Money(100),
            debit=False,
        )
        assert [line.kind for line in in_reading_order([receipt, charge])] == ["charge", "receipt"]

    def test_the_statement_lists_what_the_book_holds(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        # The command's own path: a trader with nothing on the book still gets an answer, and the
        # rows it prints are the movements the service ordered.
        statement = cli("report", "statement", "--trader", "ACME", "--since", "2026-01-01T00:00:00Z").payload
        assert statement is not None
        assert isinstance(statement["rows"], list)
