"""`declaration check` and `declaration lodge` refuse the same drafts.

The check is what the broker reads before lodging, so a check that passes a file the lodge refuses
is a phone call to the client about a lodgement that never happened.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _ready(cli: Callable[..., CliResult], number: str) -> bool:
    return bool(cli("declaration", "check", "--declaration", number).payload["ready"])


class TestTheCheck:
    def test_a_complete_draft_passes_both(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        make.line(number)
        assert _ready(cli, number) is True
        assert cli("declaration", "lodge", "--declaration", number).code == 0

    def test_a_draft_with_no_line_fails_both(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert _ready(cli, number) is False
        assert cli("declaration", "lodge", "--declaration", number).code == 2

    def test_a_missing_document_fails_both(self, cli: Callable[..., CliResult], make: Factories) -> None:
        assert cli("config", "set-required-documents", "--kind", "invoice").code == 0
        number = make.declaration()
        make.line(number)
        assert _ready(cli, number) is False
        assert cli("declaration", "lodge", "--declaration", number).code == 2

    def test_a_held_trader_fails_both(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        make.line(number)
        assert cli("trader", "hold", "ACME", "--reason", "unpaid").code == 0
        assert _ready(cli, number) is False
        assert cli("declaration", "lodge", "--declaration", number).code == 2
