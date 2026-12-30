"""The action list and the exceptions list chase the same things.

Both are read at the desk as "what needs a person today", so a thing one chases and the other does
not is a thing that falls between two reports. The rules live in one place each now; this test
pins that the two lists still agree on what they name.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories

CHASED = ("declaration_", "waiver_lapsed", "bond_expired", "transit_overdue")


def _kinds(payload: dict[str, object]) -> set[str]:
    rows = payload.get("rows", [])
    return {str(row["kind"]) for row in rows if str(row["kind"]).startswith(CHASED)}


class TestTheyAgree:
    def test_the_two_lists_name_the_same_chased_items(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        make.payment(amount="5.00")
        actions = _kinds(cli("report", "actions").payload)
        exceptions = _kinds(cli("report", "exceptions").payload)
        assert actions == exceptions

    def test_an_empty_desk_has_nothing_to_chase(self, cli: Callable[..., CliResult]) -> None:
        assert _kinds(cli("report", "actions").payload) == set()
        assert _kinds(cli("report", "exceptions").payload) == set()


class TestTheNewerLists:
    """The same question asked of the reports added since: does the list and the ledger agree."""

    def test_the_balance_report_and_the_ageing_report_name_one_number(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        balance = cli("report", "balance", "--declaration", number).payload
        aging = cli("report", "aging").payload
        assert balance["outstanding"] == aging["rows"][0]["balance"]
        assert aging["total_outstanding"] == aging["rows"][0]["balance"]

    def test_the_closeout_list_and_the_closable_answer_agree(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.shipment(reference="SHP-9")
        cli("shipment", "arrive", "SHP-9")
        assert cli("shipment", "closable", "SHP-9").payload["closable"] is True
        assert "SHP-9" in str(cli("shipment", "closeout").payload)

    def test_the_unapplied_report_and_the_credit_report_hold_the_same_money(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        make.payment(amount="5.00", allocate=False)
        unapplied = cli("report", "unapplied").payload["total"]
        credit = cli("report", "credit").payload["total_credit"]
        assert unapplied == credit
