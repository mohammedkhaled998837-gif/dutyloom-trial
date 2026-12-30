"""Editing the lines of a declaration.

Split out of :mod:`dutyloom.domain.declarations` when that module passed the size a
reviewer can hold. Every rule here is about one line of goods: adding it, changing it,
naming the preference or the licence it is declared under, moving it, and taking it off
again. They are read together because a line is one thing and these are the moments in
its life.
"""

from __future__ import annotations

from dutyloom.domain.declaration_guards import DeclarationGuards
from dutyloom.domain.validation import (
    require_code,
    require_country,
    require_description,
    require_notes,
)
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, require_not_negative
from dutyloom.quantity import Quantity
from dutyloom.spec.declarations import (
    Declaration,
    DeclarationLine,
    DeclarationLineDraft,
)
from dutyloom.spec.programs import PreferenceProgram
from dutyloom.store.pricing import PricingTerms

__all__ = ["DeclarationLineEditing"]


class DeclarationLineEditing(DeclarationGuards):
    """The line half of the declaration service, mixed into ``DeclarationService``."""

    def add_line(
        self,
        declaration_id: str,
        *,
        heading_id: str,
        description: str,
        quantity: Quantity,
        unit_price: Money,
        origin_country: str,
        preference_program_id: str | None = None,
        certificate_ref: str | None = None,
        licence_ref: str | None = None,
    ) -> Declaration:
        declaration = self.require_editable(declaration_id)
        heading = self.repos.tariff.get(heading_id)
        self._require_line_numbers(quantity, unit_price)
        certificate = self._require_preference(declaration.id, preference_program_id, certificate_ref)
        reference = require_notes(licence_ref)
        if reference is not None:
            # The same rule the dedicated command keeps: a licence reference is checked against
            # the licences the trader holds for this heading on this day, whoever wrote it -
            # the command, a cloned line or a CSV import.
            self._require_held_licence(declaration, heading.id, reference)
        draft = DeclarationLineDraft(
            heading_id=heading.id,
            description=require_description(description),
            quantity=quantity,
            unit_price=unit_price,
            origin_country=require_country(origin_country, field="origin country"),
            preference_program_id=preference_program_id,
            certificate_ref=certificate,
            licence_ref=reference,
        )
        self.repos.declarations.add_line(declaration.id, draft)
        return self.repos.declarations.get(declaration.id)

    def move_line(self, declaration_id: str, line_id: str, *, target_declaration_id: str) -> DeclarationLine:
        """Move a line onto another draft declaration of the same trader.

        A consignment split across two declarations is entered on one of them first, and the
        line that belongs on the other has to be able to follow it without being deleted and
        retyped - retyping is where the licence reference and the quantity go wrong. The line
        keeps everything about itself and lands at the end of the target's list.

        Both declarations have to be editable and belong to the same trader: a line is the goods
        on a declaration made for a trader, and moving it to somebody else's paper would change
        who is declaring what.
        """
        source = self.require_editable(declaration_id)
        target = self.require_editable(target_declaration_id)
        if source.id == target.id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "the line is already on that declaration",
                details={"declaration": source.number},
            )
        if source.trader_id != target.trader_id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a line only moves between declarations of the same trader",
                details={"from": source.number, "to": target.number},
            )
        line = self._line_of(source, line_id)
        return self.repos.declarations.move_line(line.id, target.id)

    def remove_line(self, declaration_id: str, line_id: str) -> Declaration:
        declaration = self.require_editable(declaration_id)
        self._line_of(declaration, line_id)
        self.repos.declarations.delete_line(line_id)
        return self.repos.declarations.get(declaration.id)

    def reorder_line(self, declaration_id: str, line_id: str, *, position: int) -> list[DeclarationLine]:
        """Put a line at a position in the declaration's list before it is lodged.

        The paper copy has to read in the order the invoice reads, and a line that was added
        late sits at the bottom however early it belongs on the page. Renumbering the list is
        the whole change: nothing about the goods moves, so the value and the assessment are
        what they were. Nothing may change once the declaration is lodged, because the
        assessment was made on the declaration as it stood.
        """
        declaration = self.require_editable(declaration_id)
        line = self._line_of(declaration, line_id)
        if position < 1:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a line cannot be placed before the first position",
                details={"position": position},
            )
        lines = self.repos.declarations.lines(declaration.id)
        if position > len(lines):
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "that position is past the end of the declaration's lines",
                details={"position": position, "lines": len(lines)},
            )
        return self.repos.declarations.reorder_line(declaration.id, line.id, position - 1)

    def duplicate_line(
        self, declaration_id: str, line_id: str, *, quantity: Quantity | None = None
    ) -> DeclarationLine:
        """Copy a line onto the end of the same declaration, with its references.

        The same goods often arrive in two packages with two invoice lines that say the same
        thing, and retyping the second is where the licence reference is forgotten. The copy
        takes the heading, description, price, origin and the preference and licence
        references; only the quantity may be given differently, because the second package is
        rarely the same size as the first.
        """
        declaration = self.require_editable(declaration_id)
        line = self._line_of(declaration, line_id)
        copied = line.quantity if quantity is None else quantity
        self._require_line_numbers(copied, None, line=line.id)
        created = self.repos.declarations.add_line(
            declaration.id,
            DeclarationLineDraft(
                heading_id=line.heading_id,
                description=line.description,
                quantity=copied,
                unit_price=line.unit_price,
                origin_country=line.origin_country,
                preference_program_id=line.preference_program_id,
                certificate_ref=line.certificate_ref,
                licence_ref=line.licence_ref,
            ),
        )
        self.repos.session.record("declaration_line", created.id, "duplicate", {"from": line.id})
        return created

    def split_line(
        self, declaration_id: str, line_id: str, *, quantity: Quantity
    ) -> tuple[DeclarationLine, DeclarationLine]:
        """Split part of a line's quantity onto a new line on the same declaration.

        One invoice line often covers two treatments of the same goods - part of a quantity
        under a licence and part not, or part at a preference rate and the rest at the
        ordinary rate - and the authority wants each declared separately. The stated quantity
        moves onto a new line that keeps the heading, the price, the origin and the
        references, and the line it came from keeps the remainder. Splitting by quantity
        rather than retyping keeps the total where the invoice put it, which is what the
        assessment is checked against.

        Both parts have to be positive: a split that empties the original is a rename, and one
        that asks for more than the line holds is a second line rather than a split. Nothing
        may change once the declaration is lodged.
        """
        declaration = self.require_editable(declaration_id)
        line = self._line_of(declaration, line_id)
        if quantity.is_zero():
            raise DutyloomError(
                ErrorCode.INVALID_QUANTITY,
                "a split needs a positive quantity",
                details={"line": line.id},
            )
        if quantity >= line.quantity:
            raise DutyloomError(
                ErrorCode.INVALID_QUANTITY,
                "a split has to leave some quantity on the line it came from",
                details={
                    "line": line.id,
                    "quantity": line.quantity.format(),
                    "asked": quantity.format(),
                },
            )
        split = self.repos.declarations.add_line(
            declaration.id,
            DeclarationLineDraft(
                heading_id=line.heading_id,
                description=line.description,
                quantity=quantity,
                unit_price=line.unit_price,
                origin_country=line.origin_country,
                preference_program_id=line.preference_program_id,
                certificate_ref=line.certificate_ref,
                licence_ref=line.licence_ref,
            ),
        )
        kept = self.repos.declarations.update_line(line.id, quantity=line.quantity - quantity)
        self.repos.session.record(
            "declaration_line",
            split.id,
            "split",
            {"from": line.id, "quantity": quantity.format(), "kept": kept.quantity.format()},
        )
        return kept, split

    def set_line_preference(
        self,
        declaration_id: str,
        line_id: str,
        *,
        program_code: str | None,
        certificate_ref: str | None = None,
    ) -> DeclarationLine:
        """Claim a preference program on a line, or drop the claim with no program.

        A program is a reduced rate against a certificate, and a line that claims one without
        the certificate it names is a claim the authority refuses at the desk. The certificate
        is therefore required for a program that asks for one, and refused for a program that
        does not - a certificate recorded against nothing is the same mistake seen from behind.
        """
        declaration = self.require_editable(declaration_id)
        line = self._line_of(declaration, line_id)
        if program_code is None:
            return self.repos.declarations.set_line_preference(
                line.id, preference_program_id=None, certificate_ref=None
            )
        program = self._program_for(declaration.id, require_code(program_code, field="program code"))
        certificate = self._certificate_for(program, certificate_ref)
        return self.repos.declarations.set_line_preference(
            line.id, preference_program_id=program.id, certificate_ref=certificate
        )

    def edit_line(
        self,
        declaration_id: str,
        line_id: str,
        *,
        description: str | None = None,
        heading_id: str | None = None,
        quantity: Quantity | None = None,
        unit_price: Money | None = None,
        origin_country: str | None = None,
    ) -> DeclarationLine:
        """Correct a line's heading, quantity, price, origin or description on a draft or amendment.

        A quantity read off the invoice wrong, a price that arrived in another currency, an
        origin typed from the packing list: the line is wrong and the answer is not to delete
        it and type it again, because the re-typed line lands at the end of the list and the
        licence and preference references already set on it have to be set again. Editing keeps
        the line where it is and everything else about it.

        Nothing may change once the declaration is lodged: the assessment was made from those
        numbers, and the way to change a lodged declaration is an amendment, which supersedes
        the assessment rather than editing the facts under it.
        """
        declaration = self.require_editable(declaration_id)
        line = self._line_of(declaration, line_id)
        if heading_id is not None:
            self.repos.tariff.get(heading_id)
            if line.licence_ref:
                self._require_held_licence(declaration, heading_id, line.licence_ref)
        if all(value is None for value in (description, heading_id, quantity, unit_price, origin_country)):
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "give a quantity, a price, an origin or a description to change",
                details={"line": line.id},
            )
        self._require_line_numbers(quantity, unit_price, line=line.id)
        return self.repos.declarations.update_line(
            line.id,
            heading_id=heading_id,
            description=require_description(description) if description is not None else None,
            quantity=quantity,
            unit_price=unit_price,
            origin_country=(
                require_country(origin_country, field="origin country")
                if origin_country is not None
                else None
            ),
        )

    def set_line_licence(
        self, declaration_id: str, line_id: str, *, licence_ref: str | None
    ) -> DeclarationLine:
        """Name the licence a restricted line is being lodged under, or clear it.

        The reference is checked against the licences the trader actually holds for that
        heading and that are valid on the day being lodged, because a licence number typed from
        memory is the one that turns out to be somebody else's, or expired last month.
        """
        declaration = self.require_editable(declaration_id)
        line = self._line_of(declaration, line_id)
        reference = require_notes(licence_ref)
        if reference is None:
            return self.repos.declarations.set_line_licence(line.id, None)
        self._require_held_licence(declaration, line.heading_id, reference)
        return self.repos.declarations.set_line_licence(line.id, reference)

    def _require_line_numbers(
        self, quantity: Quantity | None, unit_price: Money | None, *, line: str | None = None
    ) -> None:
        """The two numbers on a line, checked the same way by every path that writes them.

        A line can be added, copied, split or edited, and the rule about its quantity and its
        price is one rule: a line is goods, so it has a quantity, and the price is what the
        invoice says, which is never below nothing. Written out per method it was three copies
        that could drift, and the fourth path that forgot it wrote a line nobody could assess.
        """
        details = {"line": line} if line is not None else {}
        if quantity is not None and quantity.is_zero():
            raise DutyloomError(
                ErrorCode.INVALID_QUANTITY,
                "a line needs a positive quantity",
                details=details,
            )
        if unit_price is not None:
            require_not_negative(unit_price, what="unit price")

    def _require_held_licence(self, declaration: Declaration, heading_id: str, reference: str) -> None:
        """Refuse a licence reference the trader does not hold for this heading on this day.

        One rule, called from every path that writes a licence onto a line: the command that
        names it, the line added with one in hand, and the import that reads it from a file.
        A reference typed from memory is the one that turns out to be somebody else's or to have
        expired last month, and the file it lands in is the same file whichever door it came in.

        Only a restricted heading is policed. On a free heading the reference is a note about the
        file rather than a permission, and refusing it there would make a remark illegal while the
        lodgement never looks at it.
        """
        heading = self.repos.tariff.get(heading_id)
        if not heading.restricted:
            return
        held = self.repos.licences.valid_for(declaration.trader_id, heading_id, self.as_of)
        if held is None or held.reference != reference:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "the trader holds no licence with that reference for this heading on this day",
                details={
                    "declaration": declaration.number,
                    "reference": reference,
                    "heading": heading_id,
                    "as_of": self.as_of.isoformat(),
                },
            )

    def _require_preference(
        self, declaration_id: str, program_id: str | None, certificate_ref: str | None
    ) -> str | None:
        """Check a preference claim the same way whichever door it came through.

        A line can be written with its claim in hand, added from a CSV file, or given the claim
        afterwards by its own command. The rule is one rule: the program has to exist and be
        active, a program that names a certificate has to have one, and a certificate recorded
        against no program is the same mistake seen from behind. It returns the certificate to
        store, which is nothing when there is no program.
        """
        certificate = require_notes(certificate_ref)
        if program_id is None:
            if certificate:
                raise DutyloomError(
                    ErrorCode.INVALID_INPUT,
                    "a certificate reference needs the program it is claimed under",
                    details={"certificate": certificate},
                )
            return None
        program = self._program_for(declaration_id, self.repos.programs.get(program_id).code)
        return self._certificate_for(program, certificate)

    def _program_for(self, declaration_id: str, code: str) -> PreferenceProgram:
        """The active program with that code, or a refusal that says which part failed."""
        program = self.repos.programs.require_by_code(code)
        session = self.repos.session
        terms = PricingTerms.for_declaration(session, declaration_id, session.clock.now(), self.as_of)
        program = terms.program(program.id)
        if not program.active:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "that preference program is not active",
                details={"code": program.code},
            )
        return program

    def _certificate_for(self, program: PreferenceProgram, certificate_ref: str | None) -> str | None:
        """The certificate to store for a program, refusing the two ways it can be wrong."""
        certificate = require_notes(certificate_ref)
        if program.requires_certificate and not certificate:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "this program needs the certificate reference it is claimed against",
                details={"code": program.code},
            )
        if not program.requires_certificate and certificate:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "this program does not take a certificate reference",
                details={"code": program.code},
            )
        return certificate

    def _line_of(self, declaration: Declaration, line_id: str) -> DeclarationLine:
        line = self.repos.declarations.get_line(line_id)
        if line.declaration_id != declaration.id:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "that line does not belong to this declaration",
                details={"line_id": line_id, "declaration": declaration.number},
            )
        return line
