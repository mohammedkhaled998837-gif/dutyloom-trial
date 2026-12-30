"""A bonded movement carries an amount, checked once.

Moving room between two bonds is a movement of duty: it is positive, and both the service that
plans the move and the store that makes it refused a movement of nothing in their own words.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.store.bond_repo import BondBook
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_the_store_owns_it(self) -> None:
        assert hasattr(BondBook, "require_transfer")

    def test_the_rule_refuses_nothing(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.billing.require_transfer(Money(0))
        assert caught.value.code is ErrorCode.INVALID_MONEY

    def test_the_rule_refuses_a_negative_movement(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError):
            repos.billing.require_transfer(Money(-100))

    def test_the_rule_allows_a_positive_movement(self, repos: Repos) -> None:
        repos.billing.require_transfer(Money(100))


class TestTheCommand:
    def test_a_transfer_of_nothing_is_refused(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.bond(reference="B-A", limit="1000")
        make.bond(reference="B-B", limit="1000")
        assert cli("bond", "transfer", "--from", "B-A", "--to", "B-B", "--amount", "0.00").code != 0

    def test_the_amount_rule_is_not_what_stops_a_transfer_with_nothing_behind_it(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.bond(reference="B-C", limit="1000")
        make.bond(reference="B-D", limit="1000")
        result = cli("bond", "transfer", "--from", "B-C", "--to", "B-D", "--amount", "1.00")
        assert result.code != 0
