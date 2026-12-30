"""What `trader duty` lists and what it totals are the same question.

The list is for the desk to work down and the total is what the broker quotes. A charge that shows
in one and not the other is either a call about money already paid or a debt nobody works.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


def _duty(cli: Callable[..., CliResult]) -> tuple[int, list[dict[str, object]]]:
    payload = cli("trader", "duty", "ACME").payload
    return _cents(payload["outstanding_total"]), payload["rows"]


class TestTheRows:
    def test_a_charge_paid_in_full_is_listed_nowhere(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.paid()
        total, rows = _duty(cli)
        assert total == 0
        assert rows == []

    def test_a_voided_charge_with_a_balance_is_listed_nowhere(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        make.line(number)
        cli("declaration", "lodge", "--declaration", number)
        cli("declaration", "assess", "--declaration", number)
        assert _duty(cli)[0] > 0
        assert cli("declaration", "void", "--declaration", number, "--reason", "wrong file").code == 0
        total, rows = _duty(cli)
        assert total == 0
        assert rows == []

    def test_every_row_is_money_and_the_rows_add_up(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        make.lodged("DECL-2")
        total, rows = _duty(cli)
        assert len(rows) == 2
        assert all(_cents(row["outstanding"]) > 0 for row in rows)
        assert sum(_cents(row["outstanding"]) for row in rows) == total
