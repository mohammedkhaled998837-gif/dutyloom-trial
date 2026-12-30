"""A trend asks for at least one month, and both trends ask the same way."""

from __future__ import annotations

import pytest

from dutyloom.periods import require_trend_months


class TestTheRule:
    def test_no_months_is_refused(self) -> None:
        with pytest.raises(ValueError):
            require_trend_months(0)

    def test_a_negative_window_is_refused(self) -> None:
        with pytest.raises(ValueError):
            require_trend_months(-3)

    def test_one_month_is_enough(self) -> None:
        assert require_trend_months(1) == 1

    def test_a_year_is_fine(self) -> None:
        assert require_trend_months(12) == 12
