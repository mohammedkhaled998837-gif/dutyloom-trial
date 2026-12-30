"""The declaration lifecycle.

The state machine is explicit and total: every state lists the states it may move
to, and every guard that must hold before the move is checked here rather than in
the CLI. A refused transition raises :class:`~dutyloom.errors.DutyloomError` with
``invalid_transition`` and names both states, so a broker can see exactly what is
missing.

    draft -> lodged -> assessed -> paid -> released
      |        |          |         |
      |        +----------+---------+--> amended -> lodged
      |        |
      +--------+--> void
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, tzinfo

from dutyloom.clock import UTC, day_of, elapsed_days, format_instant
from dutyloom.domain.assessments import AssessmentBuild, AssessmentBuilder, Quote
from dutyloom.domain.context import Repos
from dutyloom.domain.declaration_guards import TRANSITIONS, document_readiness
from dutyloom.domain.declaration_line_edit import DeclarationLineEditing
from dutyloom.domain.declaration_views import DeclarationViews
from dutyloom.domain.quota_ledger import release_for_assessment
from dutyloom.domain.validation import (
    require_currency,
    require_notes,
    require_reason,
    require_reference,
)
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration, DeclarationDraft, DeclarationLine
from dutyloom.spec.enums import AssessmentState, DeclarationState, ShipmentStatus


@dataclass(frozen=True)
class Check:
    """One thing lodgement will ask, and whether this declaration answers it."""

    name: str
    ok: bool
    detail: str

    def to_dict(self) -> dict[str, object]:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


@dataclass(frozen=True)
class DeclarationChecks:
    """The whole set of lodgement questions, answered at once."""

    declaration: str
    checks: tuple[Check, ...]

    @property
    def ready(self) -> bool:
        return all(check.ok for check in self.checks)

    @property
    def failed(self) -> tuple[str, ...]:
        return tuple(check.name for check in self.checks if not check.ok)

    def to_dict(self) -> dict[str, object]:
        return {
            "declaration": self.declaration,
            "ready": self.ready,
            "failed": list(self.failed),
            "checks": [check.to_dict() for check in self.checks],
            "rows": [check.to_dict() for check in self.checks],
        }


@dataclass(frozen=True)
class LodgementResult:
    """What a lodgement produced: the assessment and anything worth flagging."""

    declaration: Declaration
    build: AssessmentBuild

    def to_dict(self) -> dict[str, object]:
        return {
            "declaration": self.declaration.to_dict(),
            "assessment": self.build.assessment.to_dict(),
            "totals": self.build.totals.to_dict(),
            "notices": self.build.notices,
        }


class DeclarationService(DeclarationViews, DeclarationLineEditing):
    """Creates declarations, edits their lines and moves them through the machine."""

    def __init__(self, repos: Repos, *, as_of: date | None = None) -> None:
        self.repos = repos
        self.as_of = as_of or repos.today()

    # -- creation ---------------------------------------------------------
    def create(
        self,
        *,
        number: str,
        shipment_id: str,
        currency: str,
        freight: Money,
        insurance: Money,
        other_costs: Money,
        notes: str | None = None,
    ) -> Declaration:
        shipment = self.repos.shipments.get(shipment_id)
        trader = self.repos.traders.get(shipment.trader_id)
        if not trader.can_declare:
            raise DutyloomError(
                ErrorCode.TRADER_BLOCKED,
                "no declaration may be lodged for a trader on hold or closed",
                details={"trader": trader.code, "status": trader.status.value},
            )
        code = require_currency(currency)
        rate = self.repos.fx.effective(code, self.repos.session.clock.now())
        draft = DeclarationDraft(
            number=require_reference(number, field="declaration number"),
            shipment_id=shipment.id,
            trader_id=trader.id,
            currency=code,
            fx_rate_micro=rate.rate_micro,
            freight=freight,
            insurance=insurance,
            other_costs=other_costs,
            notes=require_notes(notes),
        )
        return self.repos.declarations.create(draft)

    def discard(self, declaration_id: str, *, reason: str) -> dict[str, object]:
        """Remove a draft that was opened by mistake, and say what it was.

        A number opened against the wrong shipment, or a draft that was replaced by a copy of a
        real declaration, is not history: nothing was lodged, no assessment exists and nothing is
        owed. Leaving it in the list means every count of open work is wrong by one, so a draft
        can be discarded - and only a draft. Anything that reached the authority is voided, which
        keeps the paper, not deleted.
        """
        note = require_reason(
            reason,
            message="discarding a draft needs a reason: it stays on the audit trail",
            **{"declaration": declaration_id},
        )
        declaration = self.repos.declarations.get(declaration_id)
        if declaration.state is not DeclarationState.DRAFT:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "only a draft can be discarded; a lodged declaration is voided instead",
                details={"declaration": declaration.number, "state": declaration.state.value},
            )
        lines = self.repos.declarations.lines(declaration.id)
        self.repos.declarations.delete(declaration.id)
        self.repos.session.record(
            "declaration",
            declaration.id,
            "discard",
            {"number": declaration.number, "reason": note, "lines": len(lines)},
        )
        return {"declaration": declaration.number, "lines": len(lines), "reason": note}

    def clone(self, declaration_id: str, *, number: str, shipment_id: str) -> Declaration:
        """Copy a declaration's header and lines onto a new draft for another shipment.

        A broker enters the same goods week after week: the same heading, the same origin,
        the same price, a different vessel. Retyping the lines is where a quantity or an
        origin gets mistyped, and the error only shows up in the assessment. The copy is a
        fresh draft - no assessment, no lodgement, nothing that happened to the original
        carries over - and the notes say which declaration it came from so the file can be
        followed backwards.

        The trader comes from the shipment, not from the original: a declaration is made for
        the goods on a shipment, and copying one onto another trader's shipment would put the
        wrong party's name on the paper.
        """
        source = self.repos.declarations.get(declaration_id)
        lines = self.repos.declarations.lines(source.id)
        target = self.repos.shipments.get(shipment_id)
        created = self.create(
            number=number,
            shipment_id=target.id,
            currency=source.currency,
            freight=source.freight,
            insurance=source.insurance,
            other_costs=source.other_costs,
            notes=f"copied from {source.number}",
        )
        for line in lines:
            self._copy_line(created, line)
        self.repos.session.record(
            "declaration",
            created.id,
            "clone",
            {"from": source.number, "lines": len(lines)},
        )
        return self.repos.declarations.get(created.id)

    def duplicate(self, declaration_id: str, *, number: str, shipment_id: str) -> Declaration:
        """Copy a declaration's lines onto a new one for a repeat shipment.

        The same goods arriving again is the commonest declaration a broker writes, and
        retyping nine lines is where the ninth one goes wrong. The charge is not copied: a
        duplicate is a new declaration at today's rates and today's fx, so it starts as a draft
        with the lines and nothing assessed. Licences and certificates come across as they were
        written, because a reference that was right on the first shipment is the reference the
        second one is lodged under.
        """
        source = self.repos.declarations.get(declaration_id)
        lines = self.repos.declarations.lines(source.id)
        if not lines:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "there are no lines to copy onto the new declaration",
                details={"declaration": source.number},
            )
        created = self.create(
            number=number,
            shipment_id=shipment_id,
            currency=source.currency,
            freight=source.freight,
            insurance=source.insurance,
            other_costs=source.other_costs,
            notes=source.notes,
        )
        for line in lines:
            self._copy_line(created, line)
        return self.repos.declarations.get(created.id)

    def _copy_line(self, declaration: Declaration, line: DeclarationLine) -> None:
        """Write a copied line through the same rule every other line goes through.

        A copy is not an exemption: the licence reference on the line has to be one the
        declaration's trader holds for that heading today, and a certificate has to be the
        one the program asks for. Cloning onto another trader's shipment is exactly the case
        where copying the reference blindly puts somebody else's licence on the paper.
        """
        self.add_line(
            declaration.id,
            heading_id=line.heading_id,
            description=line.description,
            quantity=line.quantity,
            unit_price=line.unit_price,
            origin_country=line.origin_country,
            preference_program_id=line.preference_program_id,
            certificate_ref=line.certificate_ref,
            licence_ref=line.licence_ref,
        )

    def checks(self, declaration_id: str, *, at: datetime | None = None) -> DeclarationChecks:
        """Every question lodgement will ask, answered before it is asked.

        Lodgement refuses on the first problem it meets, which means a broker fixes one thing, tries
        again, and meets the next. The same rules are read here as a list, so the whole set is in
        front of them at once - and the checks are written from the same facts lodgement reads, not
        from a second copy of the rules.
        """
        declaration = self.require_editable(declaration_id)
        lines = self.repos.declarations.lines(declaration.id)
        trader = self.repos.traders.get(declaration.trader_id)
        headings = self.repos.tariff.require_many([line.heading_id for line in lines]) if lines else {}
        checks: list[tuple[str, bool, str]] = [
            (
                "trader_active",
                trader.can_declare,
                f"the trader is {trader.status.value}",
            ),
            (
                "has_lines",
                bool(lines),
                f"{len(lines)} line(s) on the declaration",
            ),
        ]
        for line in lines:
            heading = headings[line.heading_id]
            if not heading.restricted:
                continue
            if not line.licence_ref:
                checks.append(
                    (
                        f"licence_line_{line.line_no}",
                        False,
                        f"heading {heading.code} is restricted and the line has no licence",
                    )
                )
                continue
            # cap:ok licences.find answers one row by its key; it has no page size
            licence = self.repos.licences.find(trader.id, heading.id, line.licence_ref)
            if licence is None:
                checks.append(
                    (
                        f"licence_line_{line.line_no}",
                        False,
                        f"licence {line.licence_ref} is not registered for this trader on {heading.code}",
                    )
                )
            elif licence.is_revoked:
                checks.append(
                    (
                        f"licence_line_{line.line_no}",
                        False,
                        f"licence {line.licence_ref} was revoked by the authority",
                    )
                )
            elif not licence.is_valid_on(self.as_of):
                checks.append(
                    (
                        f"licence_line_{line.line_no}",
                        False,
                        f"licence {line.licence_ref} does not cover {self.as_of.isoformat()}",
                    )
                )
            else:
                checks.append(
                    (
                        f"licence_line_{line.line_no}",
                        True,
                        f"licence {line.licence_ref} covers {heading.code} on {self.as_of.isoformat()}",
                    )
                )
        if self.repos.settings.required_document_kinds() or self.repos.settings.heading_document_kinds():
            ok, detail = document_readiness(self._missing_documents(declaration, lines))
            checks.append(("documents", ok, detail))
        if lines:
            try:
                quote = self.preview(declaration.id, at=at)
            except DutyloomError as exc:
                checks.append(("prices", False, exc.message))
            else:
                checks.append(
                    ("prices", True, f"the charge would be {quote.totals.total.format(symbol='$')}")
                )
        return DeclarationChecks(
            declaration=declaration.number,
            checks=tuple(Check(name=name, ok=ok, detail=detail) for name, ok, detail in checks),
        )

    def _priced_at(self, declaration: Declaration, at: datetime) -> tuple[Declaration, str | None]:
        """Value the draft at the paperwork instant, without changing it during a preview."""
        self.repos.session.require_occurred(at)
        # The header retains the last accepted rate, including a deliberate override.
        if declaration.state is DeclarationState.AMENDED or self.repos.declarations.has_manual_fx(
            declaration.id
        ):
            return declaration, None
        rate = self.repos.fx.effective(declaration.currency, at)
        if rate.rate_micro == declaration.fx_rate_micro:
            return declaration, None
        old = declaration.to_dict()["fx_rate"]
        new = rate.to_dict()["rate"]
        notice = f"{declaration.currency} rate changed from draft {old} to lodgement {new}"
        return replace(declaration, fx_rate_micro=rate.rate_micro), notice

    def preview(self, declaration_id: str, *, at: datetime | None = None) -> Quote:
        """What this declaration would be charged if it were lodged now."""
        declaration = self.require_editable(declaration_id)
        lines = self.repos.declarations.lines(declaration.id)
        when = at or self.repos.session.clock.now()
        declaration, notice = self._priced_at(declaration, when)
        day = day_of(when, self.repos.session.timezone) if at else self.as_of
        quote = AssessmentBuilder(self.repos, as_of=day).quote(declaration, lines, at=when)
        if notice:
            quote.notices.append(notice)
        return quote

    def split(
        self, declaration_id: str, *, number: str, line_ids: list[str]
    ) -> tuple[Declaration, Declaration]:
        """Move some of a declaration's lines onto a new declaration on the same shipment.

        A split consignment is two declarations about one arrival: part of the goods clears on
        one and part on another. The lines move rather than copy - the same goods cannot be
        declared twice - and the source keeps at least one line, because a declaration with no
        lines is not a declaration, it is a number. Both must be drafts: after lodgement the
        charge has been worked out on the lines as they stood.
        """
        source = self.require_editable(declaration_id)
        lines = self.repos.declarations.lines(source.id)
        wanted = set(line_ids)
        if not wanted:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a split needs the lines that are moving",
                details={"declaration": source.number},
            )
        known = {line.id: line for line in lines}
        missing = sorted(wanted - set(known))
        if missing:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "some of those lines are not on this declaration",
                details={"declaration": source.number, "lines": missing},
            )
        if len(wanted) >= len(lines):
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a split has to leave at least one line on the declaration",
                details={"declaration": source.number, "lines": len(lines)},
            )
        created = self.create(
            number=number,
            shipment_id=source.shipment_id,
            currency=source.currency,
            freight=Money.zero(),
            insurance=Money.zero(),
            other_costs=Money.zero(),
            notes=source.notes,
        )
        for line_id in line_ids:
            self.repos.declarations.move_line(line_id, created.id)
        return self.repos.declarations.get(source.id), self.repos.declarations.get(created.id)

    # -- transitions ------------------------------------------------------
    def lodge(self, declaration_id: str, *, at: datetime | None = None) -> LodgementResult:
        """Lodge a declaration, stamped with the instant it went in.

        The desk types up yesterday's paperwork this morning, and a lodgement stamped with the
        wall clock puts March's declaration in December: the month it belongs to then reports the
        money as collected without the charge it was collected against. ``at`` is the instant the
        paperwork says, and the assessment carries the same one so the two never disagree.
        """
        declaration = self.repos.declarations.get(declaration_id)
        self._require_transition(declaration, DeclarationState.LODGED)
        when = at or self.repos.session.clock.now()
        declaration, notice = self._priced_at(declaration, when)
        effective_day = day_of(when, self.repos.session.timezone) if at else self.as_of
        lines = self.repos.declarations.lines(declaration.id)
        DeclarationService(self.repos, as_of=effective_day)._guard_lodgement(declaration, lines)
        builder = AssessmentBuilder(self.repos, as_of=effective_day)
        build = builder.build(
            declaration,
            lines,
            state=AssessmentState.FINAL,
            consume_quotas=True,
            at=when,
        )
        if notice:
            self.repos.declarations.update_costs(
                declaration.id,
                freight_cents=declaration.freight.cents,
                insurance_cents=declaration.insurance.cents,
                other_costs_cents=declaration.other_costs.cents,
                fx_rate_micro=declaration.fx_rate_micro,
            )
            build.notices.append(notice)
        lodged = self.repos.declarations.update_state(
            declaration.id,
            DeclarationState.LODGED,
            lodged_at=format_instant(when),
            payload={"assessment": build.assessment.id, "total_cents": build.totals.total.cents},
        )
        self._carry_forward(lodged, build)
        return LodgementResult(declaration=self.repos.declarations.get(declaration.id), build=build)

    def _carry_forward(self, declaration: Declaration, build: AssessmentBuild) -> None:
        """Move payments from the superseded assessment onto the new version.

        An amendment must not strand money: whatever was already allocated to the
        previous version is applied to the new one up to its total, and anything
        left over becomes unallocated credit on the payment. A declaration whose
        new total is fully covered is paid straight away.
        """
        previous = self.repos.assessments.versions(declaration.id)
        superseded = [
            version
            for version in previous
            if version.id != build.assessment.id and version.superseded_by == build.assessment.id
        ]
        for version in superseded:
            self.repos.assessments.move_allocations(
                version.id, build.assessment.id, build.assessment.total.cents
            )
            self.repos.write_offs.fit_to_charge(
                version.id,
                build.assessment.id,
                build.assessment.total.cents - self.repos.assessments.allocated_total(build.assessment.id),
                build.assessment.created_at,
            )
        if self.repos.assessments.allocated_total(build.assessment.id) >= build.assessment.total.cents:
            self.repos.declarations.update_state(
                declaration.id,
                DeclarationState.PAID,
                payload={"settled_at_lodgement": True},
            )

    def assess(self, declaration_id: str) -> Declaration:
        declaration = self.repos.declarations.get(declaration_id)
        self._require_transition(declaration, DeclarationState.ASSESSED)
        current = self.repos.assessments.current_for_declaration(declaration.id)
        if current is None:
            raise DutyloomError(
                ErrorCode.ASSESSMENT_STALE,
                "there is no assessment to accept; lodge the declaration first",
                details={"declaration": declaration.number},
            )
        assessed = self.repos.declarations.update_state(
            declaration.id, DeclarationState.ASSESSED, payload={"assessment": current.id}
        )
        # An amendment that shrinks the charge can leave the money already allocated
        # covering it in full. Without this the declaration would sit in assessed for
        # ever, never reaching paid and never releasable.
        if (
            self.repos.assessments.allocated_total(current.id)
            and self.repos.assessments.remaining_cents(current.id) == 0
        ):
            return self.mark_paid(assessed.id)
        return assessed

    def amend(self, declaration_id: str, *, reason: str) -> Declaration:
        declaration = self.repos.declarations.get(declaration_id)
        self._require_transition(declaration, DeclarationState.AMENDED)
        return self.repos.declarations.update_state(
            declaration.id,
            DeclarationState.AMENDED,
            payload={"reason": require_notes(reason) or ""},
        )

    def hold(self, declaration_id: str, *, reason: str) -> Declaration:
        """Stop a declaration for inspection, remembering what to return it to.

        An inspection happens after the duty is assessed and before the goods move,
        so only an assessed or paid declaration can be held. The state it came from
        is recorded, because clearing the hold has to put it back rather than guess
        whether the duty had been paid.
        """
        declaration = self.repos.declarations.get(declaration_id)
        self._require_transition(declaration, DeclarationState.ON_HOLD)
        note = require_reason(
            reason,
            message="an inspection hold needs a reason for the audit trail",
            **{"declaration": declaration.number},
        )
        held = self.repos.declarations.set_hold(
            declaration.id,
            held_at=format_instant(self.repos.session.clock.now()),
            reason=note,
            resume_state=declaration.state.value,
        )
        return self.repos.declarations.update_state(
            held.id, DeclarationState.ON_HOLD, payload={"reason": note}
        )

    def clear_hold(self, declaration_id: str) -> Declaration:
        """Clear an inspection hold and restore the state the declaration came from.

        A declaration held while unpaid must not come back paid, so the resume
        state recorded at the hold decides where it returns. A hold with no
        recorded resume state is refused rather than guessed at.
        """
        declaration = self.repos.declarations.get(declaration_id)
        if declaration.state is not DeclarationState.ON_HOLD:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "this declaration is not on hold",
                details={"state": declaration.state.value, "number": declaration.number},
            )
        if not declaration.resume_state:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "the hold does not record the state to return to",
                details={"number": declaration.number},
            )
        target = DeclarationState(declaration.resume_state)
        cleared = self.repos.declarations.set_hold(
            declaration.id, held_at=None, reason=None, resume_state=None
        )
        return self.repos.declarations.update_state(cleared.id, target, payload={"cleared_hold": True})

    def release(self, declaration_id: str) -> Declaration:
        declaration = self.repos.declarations.get(declaration_id)
        self._require_transition(declaration, DeclarationState.RELEASED)
        self.repos.billing.release_deferrals(declaration.id)
        released = self.repos.declarations.update_state(
            declaration.id,
            DeclarationState.RELEASED,
            released_at=format_instant(self.repos.session.clock.now()),
        )
        self._refresh_shipment(released.shipment_id)
        return released

    def void(self, declaration_id: str, *, reason: str) -> Declaration:
        """Void a declaration and the charge that came with it.

        A voided declaration is not owed, so the current assessment is voided with
        it - otherwise aging, the forecast and the month-close outstanding line
        keep chasing a charge the ledger has already abandoned. Money already
        allocated is refused: that is a refund, and a refund has its own record.
        """
        declaration = self.repos.declarations.get(declaration_id)
        self._require_transition(declaration, DeclarationState.VOID)
        for assessment in self.repos.assessments.versions(declaration.id):
            if self.repos.assessments.allocated_total(assessment.id):
                raise DutyloomError(
                    ErrorCode.INVALID_TRANSITION,
                    "money was already paid against this declaration; open a refund instead",
                    details={"declaration": declaration.number, "assessment": assessment.id},
                )
        if self.repos.billing.open_transits_for(declaration.id):
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "close the bonded movement before voiding the declaration",
                details={"declaration": declaration.number},
            )
        # Room drawn on a bond for a declaration that no longer exists has to go
        # back to the bond, or the facility slowly fills with charges nobody owes.
        self.repos.billing.release_deferrals(declaration.id)
        for assessment in self.repos.assessments.versions(declaration.id):
            if assessment.state is AssessmentState.FINAL:
                release_for_assessment(self.repos, assessment.id)
                self.repos.write_offs.fit_to_charge(
                    assessment.id, assessment.id, 0, self.repos.session.clock.now()
                )
                self.repos.assessments.mark_void(assessment.id)
        return self.repos.declarations.update_state(
            declaration.id,
            DeclarationState.VOID,
            void_reason=require_notes(reason) or "",
            payload={"reason": require_notes(reason) or ""},
        )

    def mark_paid(self, declaration_id: str) -> Declaration:
        declaration = self.repos.declarations.get(declaration_id)
        if declaration.state is DeclarationState.PAID:
            return declaration
        self._require_transition(declaration, DeclarationState.PAID)
        return self.repos.declarations.update_state(
            declaration.id, DeclarationState.PAID, payload={"settled": True}
        )

    def _refresh_shipment(self, shipment_id: str) -> None:
        if self.repos.shipments.open_declaration_count(shipment_id) == 0:
            shipment = self.repos.shipments.get(shipment_id)
            if shipment.status in {ShipmentStatus.EXPECTED, ShipmentStatus.ARRIVED}:
                self.repos.shipments.set_status(shipment_id, ShipmentStatus.CLEARED)


def transition_targets(state: DeclarationState) -> list[str]:
    """The states a declaration may move to, for help text and error messages."""
    return sorted(target.value for target in TRANSITIONS[state])


def is_settled(outstanding: Money) -> bool:
    """A declaration is settled when its outstanding total reaches zero."""
    return outstanding.cents <= 0


def age_in_days(declaration: Declaration, now: datetime, tz: tzinfo = UTC) -> int:
    """How many desk days ago a declaration was lodged, for the aging report."""
    if declaration.lodged_at is None:
        return 0
    return elapsed_days(declaration.lodged_at, now, tz)
