"""The closeout report and the per-shipment answer agree about what can be closed.

`shipment closeout` is the list the desk works down at the end of a month, and `shipment closable`
is the answer it gets when it asks about one consignment. A name in one and not the other sends
somebody to close something that will refuse, or to skip something that would have gone through.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


class TestTheCloseout:
    def test_a_shipment_that_can_be_closed_is_on_the_list(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.shipment(reference="SHP-9")
        assert cli("shipment", "arrive", "SHP-9").code == 0
        assert cli("shipment", "closable", "SHP-9").payload["closable"] is True
        listed = cli("shipment", "closeout").payload
        assert "SHP-9" in str(listed)

    def test_a_shipment_that_cannot_be_closed_is_not(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.declaration()
        assert cli("shipment", "closable", "SHP-1").payload["closable"] is False
        listed = cli("shipment", "closeout").payload
        assert "SHP-1" not in str(listed)
