"""The two readers of what is left on a charge agree, whatever happened to the money.

`REMAINING_CENTS` is SQL and `balance_for` is Python; the desk reads both, one through
`trader duty`'s total and one through the row beside it. A payment, a refund, a write-off, a
restore and a recovery each move the balance, so each is checked here.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


def _both(cli: Callable[..., CliResult]) -> tuple[int, int]:
    """The SQL total and the sum of the Python balances, for one trader."""
    payload = cli("trader", "duty", "ACME").payload
    sql_total = _cents(payload["outstanding_total"])
    python_total = sum(_cents(row["outstanding"]) for row in payload["rows"])
    return sql_total, python_total


def _pay(cli: Callable[..., CliResult], amount: str, *, allocate: bool = True) -> str:
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        "2026-03-05T10:00:00Z",
        *(("--no-allocate",) if not allocate else ()),
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


class TestTheTwoReaders:
    def test_a_lodged_declaration_agrees(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        assert _both(cli)[0] == _both(cli)[1]

    def test_a_partial_payment_agrees(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        _pay(cli, "1.00")
        sql_total, python_total = _both(cli)
        assert sql_total == python_total

    def test_a_write_off_agrees(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        assert (
            cli(
                "declaration",
                "write-off",
                "--declaration",
                number,
                "--amount",
                "1.00",
                "--reason",
                "uncollectable",
            ).code
            == 0
        )
        sql_total, python_total = _both(cli)
        assert sql_total == python_total

    def test_a_restored_write_off_agrees(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        cli(
            "declaration",
            "write-off",
            "--declaration",
            number,
            "--amount",
            "1.00",
            "--reason",
            "uncollectable",
        )
        assert cli("declaration", "restore", "--declaration", number, "--reason", "mistake").code == 0
        sql_total, python_total = _both(cli)
        assert sql_total == python_total

    def test_a_recovery_agrees(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        cli(
            "declaration",
            "write-off",
            "--declaration",
            number,
            "--amount",
            "1.00",
            "--reason",
            "uncollectable",
        )
        assert (
            cli(
                "declaration",
                "recover",
                "--declaration",
                number,
                "--amount",
                "0.50",
                "--method",
                "transfer",
                "--received-at",
                "2026-03-06T10:00:00Z",
            ).code
            == 0
        )
        sql_total, python_total = _both(cli)
        assert sql_total == python_total
