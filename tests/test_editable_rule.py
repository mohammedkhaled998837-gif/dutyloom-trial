"""Whether a declaration's lines may change is one rule.

`spec.Declaration.is_editable` and `declaration_guards.EDITABLE_STATES` listed the same two
states, so a change to one would have left the other behind. The guard asks the declaration now.
"""

from __future__ import annotations

from datetime import datetime

from dutyloom.clock import UTC
from dutyloom.domain import declaration_guards
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState


def _declaration(state: DeclarationState) -> Declaration:
    return Declaration(
        id="dcl-1",
        number="DECL-1",
        shipment_id="shp-1",
        trader_id="trd-1",
        state=state,
        currency="EUR",
        fx_rate_micro=1_100_000,
        freight=Money(0),
        insurance=Money(0),
        other_costs=Money(0),
        lodged_at=None,
        released_at=None,
        void_reason=None,
        notes=None,
        created_at=datetime(2026, 3, 2, tzinfo=UTC),
        updated_at=datetime(2026, 3, 2, tzinfo=UTC),
    )


class TestTheRule:
    def test_a_draft_is_editable(self) -> None:
        assert _declaration(DeclarationState.DRAFT).is_editable

    def test_an_amended_declaration_is_editable(self) -> None:
        assert _declaration(DeclarationState.AMENDED).is_editable

    def test_a_lodged_declaration_is_not(self) -> None:
        assert not _declaration(DeclarationState.LODGED).is_editable

    def test_there_is_no_second_list(self) -> None:
        assert not hasattr(declaration_guards, "EDITABLE_STATES")


class TestWhatOwesMoney:
    """Lodged and assessed both owe duty; the allocator and the instalment collector agree."""

    def test_a_lodged_declaration_owes(self) -> None:
        assert _declaration(DeclarationState.LODGED).owes_the_money

    def test_an_assessed_declaration_owes(self) -> None:
        assert _declaration(DeclarationState.ASSESSED).owes_the_money

    def test_a_draft_does_not(self) -> None:
        assert not _declaration(DeclarationState.DRAFT).owes_the_money

    def test_a_paid_declaration_does_not(self) -> None:
        assert not _declaration(DeclarationState.PAID).owes_the_money


class TestTheList:
    """The list of editable states is written once, in the spec."""

    def test_the_spec_holds_it(self) -> None:
        from dutyloom.spec.declarations import EDITABLE_STATES

        assert EDITABLE_STATES == (DeclarationState.DRAFT, DeclarationState.AMENDED)

    def test_the_report_modules_use_it(self) -> None:
        from dutyloom.reports import document_gaps, heading_documents, lodgement_queue
        from dutyloom.spec.declarations import EDITABLE_STATES

        assert document_gaps.OPEN_STATES is EDITABLE_STATES
        assert heading_documents.OPEN_STATES is EDITABLE_STATES
        assert lodgement_queue.OPEN_STATES is EDITABLE_STATES

    def test_the_batch_uses_it(self) -> None:
        from dutyloom.domain import lodgement_batch
        from dutyloom.spec.declarations import EDITABLE_STATES

        assert lodgement_batch.OPEN_STATES is EDITABLE_STATES
