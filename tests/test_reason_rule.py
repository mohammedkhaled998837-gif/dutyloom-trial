"""A change that has to say why is checked in one place.

Twenty-eight sites asked whether a reason was there after trimming, each with its own copy of the
check beside its own sentence. `validation.require_reason` holds the check; the sentence stays with
the action, because it names what the broker was doing.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_nothing_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_reason(None, message="closing a bond needs a reason")
        assert caught.value.code is ErrorCode.INVALID_INPUT

    def test_whitespace_is_nothing(self) -> None:
        with pytest.raises(DutyloomError):
            require_reason("   \n ", message="closing a bond needs a reason")

    def test_a_reason_comes_back_trimmed(self) -> None:
        assert require_reason("  trader gone  ", message="x") == "trader gone"

    def test_the_details_reach_the_refusal(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_reason("", message="x", bond="bnd-1")
        assert caught.value.details["bond"] == "bnd-1"


class TestEveryDoor:
    def test_closing_a_bond_without_a_reason_is_refused(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        reference = make.bond()
        assert cli("bond", "close", "--bond", reference, "--reason", "  ").code == 2

    def test_a_write_off_without_a_reason_is_refused(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        assert cli("declaration", "write-off", "--declaration", number, "--reason", "").code == 2
