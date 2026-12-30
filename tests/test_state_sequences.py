"""The state machine keeps its promises across a whole sequence.

Each case below walks a declaration or a shipment through several commands and checks the state the
desk would see after each one, because a rule that holds on its own can still be lost between steps.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _state(cli: Callable[..., CliResult], number: str) -> str:
    return str(cli("declaration", "show", "--declaration", number).payload["rows"][0]["state"])


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestDeclarationSequences:
    def test_hold_then_release_comes_back_to_the_same_state(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        assert cli("declaration", "hold", "--declaration", number, "--reason", "query").code == 0
        assert _state(cli, number) == "on_hold"
        assert cli("declaration", "clear", "--declaration", number).code == 0
        assert _state(cli, number) == "assessed"

    def test_a_paid_file_is_not_voided_but_refunded(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        """Money already paid makes a void the wrong answer: the desk opens a refund instead."""
        number = make.paid()
        assert cli("declaration", "void", "--declaration", number, "--reason", "wrong").code == 2
        assert cli("declaration", "amend", "--declaration", number, "--reason", "wrong").code == 0
        assert cli("declaration", "void", "--declaration", number, "--reason", "wrong").code == 2
        assert _state(cli, number) == "amended"

    def test_an_amendment_can_be_lodged_again(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        assert cli("declaration", "amend", "--declaration", number, "--reason", "error").code == 0
        assert _state(cli, number) == "amended"
        assert cli("declaration", "lodge", "--declaration", number).code == 0
        assert _state(cli, number) == "lodged"

    def test_a_draft_cannot_be_held(self, cli: Callable[..., CliResult], make: Factories) -> None:
        """A hold is for a file the desk is working on, not one it has not lodged yet."""
        number = make.declaration()
        make.line(number)
        assert cli("declaration", "hold", "--declaration", number, "--reason", "query").code == 2
        assert _state(cli, number) == "draft"


class TestTheEdges:
    def test_a_draft_can_be_voided_without_being_lodged(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        make.line(number)
        assert cli("declaration", "void", "--declaration", number, "--reason", "opened twice").code == 0
        assert _state(cli, number) == "void"

    def test_a_released_declaration_is_reopened_by_an_amendment(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.paid()
        assert cli("declaration", "release", "--declaration", number).code == 0
        assert _state(cli, number) == "released"
        assert cli("declaration", "amend", "--declaration", number, "--reason", "error").code == 0
        assert _state(cli, number) == "amended"


class TestShipmentSequences:
    def test_a_shipment_with_a_lodged_declaration_cannot_be_cancelled(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        assert cli("shipment", "cancel", "SHP-1", "--reason", "lost").code == 2

    def test_an_arrived_shipment_can_be_closed_and_reopened(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.shipment(reference="SHP-9")
        assert cli("shipment", "arrive", "SHP-9").code == 0
        assert cli("shipment", "close", "SHP-9").code == 0
        assert cli("shipment", "reopen", "SHP-9", "--reason", "too early").code == 0
