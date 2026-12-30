"""Collecting an instalment and paying a plan off both touch money, and both can be looked at first.

The instalment collector is the one that runs unattended, so its preview has to be the same code
path as its write: a preview that took the money would be discovered a month later.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


def test_an_instalment_plan_writes_nothing(
    lodged: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    plan = make.plan(lodged["assessment_id"])
    payment = make.payment(amount="10.00", allocate=False)
    before = db_fingerprint(database)
    result = cli(
        "payment",
        "plan-pay",
        "--plan",
        plan,
        "--next",
        "--payment",
        payment,
        "--amount",
        "10.00",
        "--dry-run",
    )
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before


def test_a_payoff_plan_writes_nothing(
    lodged: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    plan = make.plan(lodged["assessment_id"])
    payment = make.payment(amount="10.00", allocate=False)
    before = db_fingerprint(database)
    result = cli("payment", "plan-payoff", "--plan", plan, "--payment", payment, "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before
