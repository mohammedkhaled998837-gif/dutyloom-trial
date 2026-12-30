"""Every command that names a program by code refuses an unknown code the same way.

Two program commands and two quota commands each looked a program up by code and each wrote the
refusal out. They all ask ``ProgramsRepo.require_by_code`` now, so the refusal has one wording and
one place.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult


class TestTheStoreOwnsIt:
    def test_the_repo_names_the_code(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.programs.require_by_code("NOPE")
        assert caught.value.code is ErrorCode.NOT_FOUND
        assert caught.value.details["code"] == "NOPE"


class TestEveryDoor:
    @pytest.mark.parametrize(
        "args",
        [
            ("program", "activate", "NOPE"),
            ("program", "deactivate", "NOPE"),
            ("program", "show", "NOPE"),
        ],
    )
    def test_the_program_commands_refuse_it(
        self, cli: Callable[..., CliResult], args: tuple[str, ...]
    ) -> None:
        assert cli(*args).code == 2

    def test_the_quota_command_refuses_it(self, cli: Callable[..., CliResult]) -> None:
        assert (
            cli(
                "quota",
                "open",
                "--heading",
                "8471.30",
                "--period-start",
                "2026-03-01",
                "--period-end",
                "2026-03-31",
                "--limit",
                "10",
                "--rate",
                "5",
                "--program",
                "NOPE",
            ).code
            == 2
        )
