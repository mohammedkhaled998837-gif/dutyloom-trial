"""Every shipment door refuses an unknown reference the same way.

Ten command sites looked a shipment up by reference and, when it was missing, raised a bare
Click exception: exit 1, a plain sentence, and no error envelope for a ``--format json`` caller
to read. Every other refusal in the tool is a ``DutyloomError`` with a code and details. These
doors ask ``ShipmentsRepo.require_by_reference`` now, so they refuse like the rest.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult


class TestTheStoreOwnsIt:
    def test_the_repo_names_the_reference(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.shipments.require_by_reference("NOPE")
        assert caught.value.code is ErrorCode.NOT_FOUND
        assert caught.value.details["reference"] == "NOPE"


class TestEveryDoor:
    @pytest.mark.parametrize(
        "args",
        [
            ("declaration", "lodge-batch", "--shipment", "NOPE"),
            ("declaration", "release-batch", "--shipment", "NOPE"),
            ("shipment", "cancel", "--shipment", "NOPE", "--reason", "test"),
            ("shipment", "close", "--shipment", "NOPE"),
            ("shipment", "closable", "--shipment", "NOPE"),
            ("shipment", "reopen", "--shipment", "NOPE", "--reason", "test"),
            ("shipment", "history", "--shipment", "NOPE"),
            ("shipment", "manifest", "--shipment", "NOPE"),
            ("shipment", "declarations", "--shipment", "NOPE"),
        ],
    )
    def test_the_door_refuses_with_the_envelope(
        self, cli: Callable[..., CliResult], args: tuple[str, ...]
    ) -> None:
        result = cli(*args)
        # 2 is the not-found exit the error envelope carries; the bare Click exception these
        # doors used to raise exited 1 with no code and nothing for a JSON caller to read.
        assert result.code == 2
