"""Every setting that is a number of days is checked, and every rate is a rate.

Each setter wrote its own comparison and its own sentence, and two of them wrote none: a negative
tax rate and a negative drawback rate went into the store and came back out as a rule the desk was
charging by. `require_days` and `refuse_negative_rate` hold the two checks now.
"""

from __future__ import annotations

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.rates import Rate
from dutyloom.store.settings_repo import require_days


class TestTheDayRule:
    def test_a_count_below_the_floor_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_days(-1, minimum=0, what="lodgement window")
        assert caught.value.code is ErrorCode.INVALID_INPUT
        assert caught.value.details["minimum"] == 0

    def test_the_refusal_names_the_setting(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_days(0, minimum=1, what="hold review window")
        assert "hold review window" in caught.value.message

    def test_a_count_at_the_floor_passes(self) -> None:
        assert require_days(1, minimum=1, what="hold review window") == 1


class TestTheSetters:
    def test_the_tax_rate_refuses_a_negative(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.settings.set_tax_rate(Rate(-1))
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_the_drawback_rate_refuses_a_negative(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.settings.set_drawback(claim_rate=Rate(-1), window_days=30)
        assert caught.value.code is ErrorCode.INVALID_RATE

    def test_the_hold_window_refuses_zero(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.settings.set_hold_review_days(0)
        assert caught.value.code is ErrorCode.INVALID_INPUT

    def test_a_zero_lodgement_window_is_allowed(self, repos: Repos) -> None:
        repos.settings.set_lodgement_window_days(0)
        assert repos.settings.lodgement_window_days() == 0
