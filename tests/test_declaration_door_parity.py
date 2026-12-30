"""A declaration named by number is refused the same way at every door.

`declaration merge` and `report drift` looked the declaration up themselves and refused with a
bare Click exception or a hand-written error. Both ask `DeclarationsRepo.require_by_number` now,
so `declaration show` and these two say the same thing.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheStoreOwnsIt:
    def test_the_repo_names_the_number(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.declarations.require_by_number("NOPE")
        assert caught.value.code is ErrorCode.NOT_FOUND
        assert caught.value.details["number"] == "NOPE"


class TestEveryDoor:
    @pytest.mark.parametrize(
        "args",
        [
            ("declaration", "show", "NOPE"),
            ("declaration", "merge", "NOPE", "--into", "ALSO-NOPE", "--reason", "test"),
            ("report", "drift", "--declaration", "NOPE"),
        ],
    )
    def test_the_door_refuses_with_the_envelope(
        self, cli: Callable[..., CliResult], args: tuple[str, ...]
    ) -> None:
        assert cli(*args).code == 2

    def test_merge_refuses_the_target_too(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert cli("declaration", "merge", number, "--into", "NOPE", "--reason", "test").code == 2


class TestTheHeadingDoor:
    def test_config_set_refuses_an_unknown_heading(self, cli: Callable[..., CliResult]) -> None:
        assert (
            cli(
                "config",
                "set",
                "--heading",
                "NOPE",
                "--key",
                "duty_rate",
                "--value",
                "5",
            ).code
            == 2
        )
