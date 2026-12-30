"""`make.dispute` and `make.write_off` set up the two states the desk reaches at a month end.

Both were written out by hand in several tests, with the reason and the amount chosen each time.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheFactories:
    def test_the_dispute_factory_opens_one(self, cli: Callable[..., CliResult], make: Factories) -> None:
        dispute = make.dispute(make.lodged())
        assert cli("dispute", "show", "--dispute", dispute).code == 0
        assert cli("dispute", "show", "--dispute", dispute).payload["rows"][0]["state"] == "open"

    def test_the_write_off_factory_moves_the_balance(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        before = _cents(cli("trader", "duty", "ACME").payload["outstanding_total"])
        make.write_off(number, amount="1.00")
        after = _cents(cli("trader", "duty", "ACME").payload["outstanding_total"])
        assert before - after == 100
