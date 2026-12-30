"""A licence reference is refused as a duplicate in one way.

The domain checked before writing and the store caught the database's unique violation, each
with its own copy of the sentence. Both raise `spec.licences.duplicate_reference` now.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.errors import ErrorCode
from dutyloom.spec.licences import duplicate_reference
from tests.conftest import CliResult


class TestTheRule:
    def test_it_names_the_reference(self) -> None:
        error = duplicate_reference("LIC-1")
        assert error.code is ErrorCode.DUPLICATE_REFERENCE
        assert error.details["reference"] == "LIC-1"

    def test_it_says_where_the_clash_is(self) -> None:
        assert "this trader and heading" in duplicate_reference("LIC-1").message


class TestEveryDoor:
    def test_the_store_refuses_a_second_reference(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        # seeded gives ACME the 8471.30 heading; a second licence with the same reference on it
        # is the clash the database constraint reports and the store now words itself.
        first = cli(
            "licence",
            "add",
            "--trader",
            "ACME",
            "--heading",
            "8471.30",
            "--authority",
            "MoT",
            "--reference",
            "LIC-DUP",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        assert first.code == 0
        again = cli(
            "licence",
            "add",
            "--trader",
            "ACME",
            "--heading",
            "8471.30",
            "--authority",
            "MoT",
            "--reference",
            "LIC-DUP",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        assert again.code == 2
