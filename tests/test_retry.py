"""Retry policy arithmetic and the transient-failure path."""

from __future__ import annotations

import sqlite3

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.retry import RetryPolicy, is_busy, retry_call


class TestPolicyArithmetic:
    def test_delays_double_until_the_ceiling(self) -> None:
        policy = RetryPolicy(attempts=6, base_delay=0.1, max_delay=0.5, jitter_ratio=0.0)
        assert [policy.delay_for(n) for n in range(1, 6)] == [0.1, 0.2, 0.4, 0.5, 0.5]

    def test_jitter_stays_inside_the_band(self) -> None:
        policy = RetryPolicy(attempts=3, base_delay=1.0, max_delay=1.0, jitter_ratio=0.25)
        assert policy.delay_for(1, random_value=0.0) == pytest.approx(0.75)
        assert policy.delay_for(1, random_value=1.0) == pytest.approx(1.25)
        assert policy.delay_for(1, random_value=0.5) == pytest.approx(1.0)

    def test_a_zero_attempt_policy_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            RetryPolicy(attempts=0)
        assert caught.value.code is ErrorCode.CONFIG_INVALID

    def test_negative_delays_are_refused(self) -> None:
        with pytest.raises(DutyloomError):
            RetryPolicy(base_delay=-1.0)

    def test_jitter_above_one_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            RetryPolicy(jitter_ratio=1.0)

    def test_attempt_zero_has_no_delay(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            RetryPolicy().delay_for(0)
        assert caught.value.code is ErrorCode.INVALID_INPUT

    def test_policy_serialises_for_the_config_report(self) -> None:
        assert RetryPolicy(attempts=3).to_dict()["attempts"] == 3


class TestRetryCall:
    def test_a_transient_failure_is_retried_until_it_clears(self) -> None:
        waits: list[float] = []
        calls: list[int] = []

        def flaky() -> str:
            calls.append(1)
            if len(calls) < 3:
                raise sqlite3.OperationalError("database is locked")
            return "done"

        result = retry_call(
            flaky,
            policy=RetryPolicy(attempts=4, jitter_ratio=0.0),
            retry_on=(sqlite3.OperationalError,),
            should_retry=is_busy,
            sleep=waits.append,
            random_value=lambda: 0.5,
        )
        assert result == "done"
        assert len(calls) == 3
        assert len(waits) == 2

    def test_a_failure_that_is_not_transient_is_raised_as_it_is(self) -> None:
        def broken() -> None:
            raise sqlite3.OperationalError("no such column: nonsense")

        with pytest.raises(sqlite3.OperationalError):
            retry_call(
                broken,
                retry_on=(sqlite3.OperationalError,),
                should_retry=is_busy,
                sleep=lambda _: None,
            )

    def test_exhausting_the_policy_reports_the_last_failure(self) -> None:
        def always_busy() -> None:
            raise sqlite3.OperationalError("database is locked")

        with pytest.raises(DutyloomError) as caught:
            retry_call(
                always_busy,
                policy=RetryPolicy(attempts=2, jitter_ratio=0.0),
                retry_on=(sqlite3.OperationalError,),
                should_retry=is_busy,
                sleep=lambda _: None,
                describe="begin transaction",
            )
        assert caught.value.code is ErrorCode.DATABASE_BUSY
        assert caught.value.details["attempts"] == 2
        assert "begin transaction" in caught.value.message

    def test_an_unrelated_exception_is_never_caught(self) -> None:
        def wrong() -> None:
            raise ValueError("a bug, not a busy database")

        with pytest.raises(ValueError):
            retry_call(wrong, retry_on=(sqlite3.OperationalError,), sleep=lambda _: None)

    @pytest.mark.parametrize("message", ["database is locked", "database table is busy"])
    def test_busy_messages_are_recognised(self, message: str) -> None:
        assert is_busy(sqlite3.OperationalError(message))

    def test_other_messages_are_not(self) -> None:
        assert not is_busy(sqlite3.OperationalError("disk I/O error"))
