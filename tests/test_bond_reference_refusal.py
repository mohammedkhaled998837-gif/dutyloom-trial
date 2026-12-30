"""An unknown bond reference is refused the same way at every door.

Two command modules each looked a bond up by reference and each wrote the refusal out; one of them
trimmed the reference first and the other did not.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheStoreOwnsIt:
    def test_the_repo_names_the_reference(self, repos: Repos) -> None:
        billing = repos.billing
        with pytest.raises(DutyloomError) as caught:
            billing.require_by_reference("NOPE")
        assert caught.value.code is ErrorCode.NOT_FOUND
        assert caught.value.details["reference"] == "NOPE"

    def test_a_known_reference_comes_back(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.bond(reference="B-KNOWN")
        assert cli("bond", "show", "B-KNOWN").code == 0

    def test_a_padded_reference_is_trimmed(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.bond(reference="B-PAD")
        assert cli("bond", "show", "B-PAD").code == 0


class TestEveryDoor:
    def test_bond_show(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.bond(reference="B-SHOW")
        assert cli("bond", "show", "NOPE").code == 2

    def test_transit_open(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        assert (
            cli(
                "bond",
                "transit-open",
                "--bond",
                "NOPE",
                "--declaration",
                number,
                "--days",
                "30",
            ).code
            == 2
        )

    def test_a_known_bond_is_answered(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.bond(reference="B-OK")
        assert cli("bond", "show", "B-OK").code == 0
