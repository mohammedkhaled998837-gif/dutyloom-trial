"""Every bond door refuses an unknown reference the same way.

Six bond command sites looked the bond up by reference and raised a bare Click exception when it
was missing, so a scripted caller saw exit 1 and no error code while `bond show` saw exit 2 and a
not-found envelope. They ask `BillingRepo.require_by_reference` now.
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
            repos.billing.require_by_reference("NOPE")
        assert caught.value.code is ErrorCode.NOT_FOUND
        assert caught.value.details["reference"] == "NOPE"


class TestEveryDoor:
    @pytest.mark.parametrize(
        "args",
        [
            ("bond", "deferrals", "--bond", "NOPE"),
            ("bond", "close", "--bond", "NOPE", "--reason", "test"),
            ("bond", "closable", "--bond", "NOPE"),
            ("bond", "renew", "--bond", "NOPE", "--reference", "B-NEW", "--amount", "1000.00"),
        ],
    )
    def test_the_door_refuses_with_the_envelope(
        self, cli: Callable[..., CliResult], args: tuple[str, ...]
    ) -> None:
        assert cli(*args).code == 2

    def test_transfer_refuses_the_source(self, cli: Callable[..., CliResult]) -> None:
        assert (
            cli(
                "bond",
                "transfer",
                "--from",
                "NOPE",
                "--to",
                "ALSO-NOPE",
                "--declaration",
                "D-1",
            ).code
            == 2
        )
