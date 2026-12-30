"""`closable` and `close` answer the same question.

A report that says a consignment or a facility can be closed is a promise: the broker closes the
month on it. If `close` then refuses, the report was wrong. Each case asks both and requires the
same answer.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


class TestShipments:
    def test_an_open_declaration_keeps_it_open(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.declaration()
        assert cli("shipment", "closable", "SHP-1").payload["closable"] is False
        assert cli("shipment", "close", "SHP-1").code == 2

    def test_a_shipment_that_has_not_arrived_is_refused_by_both(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.shipment(reference="SHP-9")
        assert cli("shipment", "closable", "SHP-9").payload["closable"] is False
        assert cli("shipment", "close", "SHP-9").code == 2

    def test_an_arrived_shipment_with_no_declarations_closes(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.shipment(reference="SHP-9")
        assert cli("shipment", "arrive", "SHP-9").code == 0
        assert cli("shipment", "closable", "SHP-9").payload["closable"] is True
        assert cli("shipment", "close", "SHP-9").code == 0

    def test_a_closed_shipment_is_not_closable_again(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.shipment(reference="SHP-9")
        assert cli("shipment", "arrive", "SHP-9").code == 0
        assert cli("shipment", "close", "SHP-9").code == 0
        assert cli("shipment", "closable", "SHP-9").payload["closable"] is False
        assert cli("shipment", "close", "SHP-9").code == 2


class TestBonds:
    def test_a_bond_with_room_in_use_is_not_closable(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond(limit="1000")
        assert (
            cli(
                "bond",
                "defer",
                "--bond",
                reference,
                "--declaration",
                lodged["declaration"],
                "--amount",
                "400",
            ).code
            == 0
        )
        assert cli("bond", "closable", reference).payload["closable"] is False
        assert cli("bond", "close", reference, "--reason", "done with it").code == 2

    def test_a_free_bond_closes(self, cli: Callable[..., CliResult], make: Factories) -> None:
        reference = make.bond()
        assert cli("bond", "closable", reference).payload["closable"] is True
        assert cli("bond", "close", reference, "--reason", "done with it").code == 0
