"""A statement closes where the balance says the trader stands.

`trader statement` walks a period and reports what it closes at; `trader balance` reports the debt as
it stands. Asked about the same period, the closing figure has to be the balance - otherwise the
letter the trader receives disagrees with the ledger behind it.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def test_the_closing_figure_is_the_balance(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="100.00", allocate=True)
    statement = cli(
        "trader", "statement", "ACME", "--from", "2026-03-01T00:00:00Z", "--to", "2026-03-31T23:59:59Z"
    )
    balance = cli("trader", "balance", "ACME")
    assert statement.code == 0, statement.text
    assert balance.code == 0
    assert statement.payload is not None
    assert balance.payload is not None
    assert _cents(statement.payload["closing"]) == _cents(balance.payload["outstanding"])
