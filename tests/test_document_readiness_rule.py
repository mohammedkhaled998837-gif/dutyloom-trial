"""The documents sentence is written once.

The readiness report and the lodgement check each built the same sentence from the same list of
missing documents. `declaration_guards.document_readiness` writes it for both, so a broker cannot
be told the file is complete by one path and refused by the other.
"""

from __future__ import annotations

from dutyloom.domain.declaration_guards import document_readiness


class TestTheRule:
    def test_nothing_missing_reads_complete(self) -> None:
        ok, detail = document_readiness([])
        assert ok is True
        assert detail == "every document this regime and these headings ask for is filed"

    def test_a_missing_document_is_named(self) -> None:
        ok, detail = document_readiness(["invoice", "packing list"])
        assert ok is False
        assert detail == "no invoice, packing list filed"

    def test_one_missing_document_reads_the_same(self) -> None:
        ok, detail = document_readiness(["certificate of origin"])
        assert ok is False
        assert detail == "no certificate of origin filed"
