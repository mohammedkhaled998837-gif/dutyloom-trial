"""Storing a refund claim."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.enums import RefundState
from tests.conftest import CliResult


def _assessment(repos: Repos) -> tuple[str, str]:
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    assessment = repos.assessments.current_for_declaration(declaration.id)
    assert assessment is not None
    return assessment.id, declaration.trader_id


class TestRefundStorage:
    def test_a_claim_opens_in_the_open_state(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        assessment_id, trader_id = _assessment(repos)
        claim = repos.refunds.create(
            assessment_id=assessment_id,
            trader_id=trader_id,
            amount=Money(2500),
            reason="amended downward",
        )
        assert claim.state is RefundState.OPEN
        assert claim.amount.cents == 2500
        assert claim.is_open

    def test_a_claim_moves_through_its_states(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        assessment_id, trader_id = _assessment(repos)
        claim = repos.refunds.create(
            assessment_id=assessment_id, trader_id=trader_id, amount=Money(1000), reason="duplicate"
        )
        submitted = repos.refunds.transition(claim.id, RefundState.SUBMITTED)
        assert submitted.submitted_at is not None
        approved = repos.refunds.transition(claim.id, RefundState.APPROVED, note="agreed")
        assert approved.decided_at is not None
        assert approved.decision_note == "agreed"
        paid = repos.refunds.transition(claim.id, RefundState.PAID, reference="REF-9")
        assert paid.paid_at is not None
        assert paid.reference == "REF-9"
        assert not paid.is_open

    def test_open_claims_list_only_the_unfinished(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        assessment_id, trader_id = _assessment(repos)
        claim = repos.refunds.create(
            assessment_id=assessment_id, trader_id=trader_id, amount=Money(500), reason="x"
        )
        assert len(repos.refunds.open_claims()) == 1
        repos.refunds.transition(claim.id, RefundState.REJECTED, note="no")
        assert repos.refunds.open_claims() == []

    def test_an_unknown_claim_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.refunds.get("rfd_nope")
        assert caught.value.code is ErrorCode.NOT_FOUND
