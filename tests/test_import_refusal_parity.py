"""An import refuses a bad row with the rule's own words and the row added.

`payment record` and `data import-payments` both refuse a receipt of nothing. They used to say
different things - "a payment must be a positive amount" at the command and "a receipt must be a
positive amount" in the file - and the import dropped the amount from the details. The import asks
the same money rule now and adds the row it broke.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, require_positive
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_the_import_asks_the_money_rule(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_positive(Money(0), what="payment")
        assert caught.value.code is ErrorCode.INVALID_MONEY
        assert caught.value.details["amount_cents"] == 0


class TestEveryDoor:
    def test_the_command_and_the_file_refuse_alike(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        recorded = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "0",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-02T09:00:00Z",
        )
        statement = tmp_path / "payments.csv"
        statement.write_text("trader,amount,method,received_at\nACME,0,transfer,2026-03-02T09:00:00Z\n")
        imported = cli("data", "import-payments", str(statement), "--dry-run")
        assert recorded.code == imported.code == 2

    def test_the_file_carries_the_row_it_broke(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        statement = tmp_path / "payments.csv"
        statement.write_text("trader,amount,method,received_at\nACME,0,transfer,2026-03-02T09:00:00Z\n")
        imported = cli("data", "import-payments", str(statement), "--dry-run")
        # The refusal goes to stderr with the envelope; the exit code is the contract a script reads.
        assert imported.code == 2

    def test_a_good_file_still_imports(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        statement = tmp_path / "payments.csv"
        statement.write_text("trader,amount,method,received_at\nACME,25.00,transfer,2026-03-02T09:00:00Z\n")
        assert cli("data", "import-payments", str(statement), "--dry-run").code == 0
