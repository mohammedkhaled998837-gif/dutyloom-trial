"""The allocation plan is the allocation, undone.

The plan and the run used to be two walks of the same queue: the plan previewed which charges the
money would reach, and the run walked again. The plan now runs the allocation inside a savepoint,
so a plan that names a charge is a plan the allocation reaches.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult
from tests.factories import Factories


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code in (0, 1), result.text
    assert result.payload is not None
    return result.payload


class TestThePlanIsTheRun:
    def test_the_plan_writes_no_allocation(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        payment = make.payment(amount="1000.00")
        _json(cli("payment", "allocate", "--payment", payment, "--dry-run"))
        aging = _json(cli("report", "aging"))["rows"][0]
        assert aging["paid"] == "$0.00"
        assert cli("declaration", "summary", number).code == 0

    def test_the_plan_and_the_run_agree_on_the_rows(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        payment = make.payment(amount="1000.00")
        plan = _json(cli("payment", "allocate", "--payment", payment, "--dry-run"))
        run = _json(cli("payment", "allocate", "--payment", payment))
        assert plan["rows"] == run["rows"]

    def test_a_cap_plans_part_of_the_credit(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        payment = make.payment(amount="1000.00")
        plan = _json(cli("payment", "allocate", "--payment", payment, "--dry-run", "--max", "10"))
        assert plan["rows"][0]["amount"] == "$8.80"
        assert plan["unallocated"] == "$991.20"

    def test_the_cap_limits_the_run_too(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        payment = make.payment(amount="1000.00")
        run = _json(cli("payment", "allocate", "--payment", payment, "--max", "10"))
        assert run["rows"][0]["amount"] == "$8.80"
        assert run["unallocated"] == "$991.20"

    def test_a_reversed_payment_is_refused_by_both(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        payment = make.payment(amount="100.00")
        cli("payment", "reverse", "--payment", payment, "--reason", "bounced")
        assert cli("payment", "allocate", "--payment", payment, "--dry-run").code != 0
        assert cli("payment", "allocate", "--payment", payment).code != 0
