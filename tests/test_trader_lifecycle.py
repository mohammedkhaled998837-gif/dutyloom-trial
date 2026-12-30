"""A trader's record moves through registration, a hold and a ceiling.

Every step here changes what the desk will let him do next: a hold stops new declarations, a ceiling
stops one above the exposure, and a lifted hold puts him back in the book.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheRecord:
    def test_a_hold_stops_a_lodgement_and_release_lets_it_through(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        make.line(number)
        assert cli("trader", "hold", "ACME", "--reason", "unpaid").code == 0
        assert cli("declaration", "lodge", "--declaration", number).code == 2
        assert cli("trader", "release", "ACME").code == 0
        assert cli("declaration", "lodge", "--declaration", number).code == 0

    def test_a_ceiling_under_the_exposure_is_refused(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        duty = _cents(cli("trader", "duty", "ACME").payload["outstanding_total"])
        assert cli("trader", "credit-limit", "ACME", "--limit", "0.01").code == 2
        assert cli("trader", "credit-limit", "ACME", "--limit", str((duty + 100) / 100)).code == 0

    def test_clearing_the_ceiling_leaves_no_limit(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "credit-limit", "ACME", "--limit", "1000").code == 0
        assert cli("trader", "credit-limit", "ACME", "--clear").code == 0
        assert cli("trader", "credit-limit", "ACME", "--clear").payload["credit_limit"] is None

    def test_a_contact_change_is_read_back(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "update", "ACME", "--email", "desk@example.test").code == 0
        assert cli("trader", "show", "ACME").payload["rows"][0]["email"] == "desk@example.test"
