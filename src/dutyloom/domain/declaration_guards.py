"""The rules that decide whether a declaration may move, kept beside the service.

Split out of :mod:`dutyloom.domain.declarations` when that module passed the size a
reviewer can hold. Every rule here answers one question - may this declaration be
edited, may it move to that state, may it be lodged, and what would refuse it - and
they are read together because they are the same rules asked at different moments.
"""

from __future__ import annotations

from datetime import date

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.spec.declarations import Declaration, DeclarationLine
from dutyloom.spec.enums import DeclarationState, ShipmentStatus
from dutyloom.spec.traders import Trader

TRANSITIONS: dict[DeclarationState, frozenset[DeclarationState]] = {
    DeclarationState.DRAFT: frozenset({DeclarationState.LODGED, DeclarationState.VOID}),
    DeclarationState.LODGED: frozenset(
        {
            DeclarationState.ASSESSED,
            DeclarationState.PAID,
            DeclarationState.AMENDED,
            DeclarationState.VOID,
        }
    ),
    DeclarationState.ASSESSED: frozenset(
        {
            DeclarationState.PAID,
            DeclarationState.ON_HOLD,
            DeclarationState.AMENDED,
            DeclarationState.VOID,
        }
    ),
    DeclarationState.PAID: frozenset(
        {
            DeclarationState.RELEASED,
            DeclarationState.AMENDED,
            DeclarationState.ASSESSED,
            DeclarationState.ON_HOLD,
        }
    ),
    DeclarationState.ON_HOLD: frozenset(
        {DeclarationState.ASSESSED, DeclarationState.PAID, DeclarationState.AMENDED}
    ),
    DeclarationState.RELEASED: frozenset({DeclarationState.AMENDED}),
    DeclarationState.AMENDED: frozenset({DeclarationState.LODGED, DeclarationState.VOID}),
    DeclarationState.VOID: frozenset(),
}


__all__ = ["TRANSITIONS", "DeclarationGuards", "document_readiness"]


def document_readiness(missing: list[str]) -> tuple[bool, str]:
    """Whether the documents this regime asks for are all filed, and the sentence either way.

    The readiness report and the lodgement check each built this sentence, so a broker reading
    one could be told the file was complete while the other refused it. One wording, one place.
    """
    if not missing:
        return True, "every document this regime and these headings ask for is filed"
    return False, f"no {', '.join(missing)} filed"


class DeclarationGuards:
    """The checks a declaration has to pass, mixed into ``DeclarationService``."""

    repos: Repos
    as_of: date

    def require_editable(self, declaration_id: str, *, what: str = "lines") -> Declaration:
        """Refuse a change to a declaration that is no longer open.

        Public and noun-taking because the desk asks this from two places: a line edit and a cost
        edit. They used to build their own refusals with their own wording, so a broker could be
        told costs were closed while the same declaration still took a line. One sentence, one
        place; the caller only says which noun it is refusing.
        """
        declaration = self.repos.declarations.get(declaration_id)
        if not declaration.is_editable:
            raise DutyloomError(
                ErrorCode.DECLARATION_NOT_OPEN,
                f"{what} can only change on a draft or amended declaration",
                details={"state": declaration.state.value, "number": declaration.number},
            )
        return declaration

    def require_transition(self, declaration: Declaration, target: DeclarationState) -> None:
        """Refuse a move the state machine does not allow.

        Public because a preview asks the same question the move does: a dry run that
        refuses what the real command would accept is as wrong as one that promises what
        the real command would refuse.
        """
        allowed = TRANSITIONS[declaration.state]
        if target not in allowed:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                f"a declaration in {declaration.state.value} cannot move to {target.value}",
                details={
                    "from": declaration.state.value,
                    "to": target.value,
                    "allowed": sorted(state.value for state in allowed),
                },
            )

    def _require_transition(self, declaration: Declaration, target: DeclarationState) -> None:
        self.require_transition(declaration, target)

    def _guard_lodgement(self, declaration: Declaration, lines: list[DeclarationLine]) -> None:
        trader = self.repos.traders.get(declaration.trader_id)
        if not trader.can_declare:
            raise DutyloomError(
                ErrorCode.TRADER_BLOCKED,
                "the trader on this declaration is not active",
                details={"trader": trader.code, "status": trader.status.value},
            )
        if trader.credit_limit is not None:
            exposure = self.repos.assessments.outstanding_total(trader.id)
            if exposure.cents >= trader.credit_limit.cents:
                raise DutyloomError(
                    ErrorCode.CREDIT_LIMIT_EXCEEDED,
                    "the trader owes at or above their credit ceiling; take the money first",
                    details={
                        "trader": trader.code,
                        "exposure": exposure.format(),
                        "credit_limit": trader.credit_limit.format(),
                    },
                )
        missing = self._missing_documents(declaration, lines)
        if missing:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "the declaration is missing a document the desk asks for",
                details={"number": declaration.number, "missing": missing},
            )
        if not lines:
            raise DutyloomError(
                ErrorCode.DECLARATION_EMPTY,
                "a declaration needs at least one line before it can be lodged",
                details={"number": declaration.number},
            )
        window = self.repos.settings.lodgement_window_days()
        if window > 0:
            shipment = self.repos.shipments.get(declaration.shipment_id)
            days_since = (self.as_of - day_of(shipment.arrival_at, self.repos.session.timezone)).days
            if days_since > window:
                raise DutyloomError(
                    ErrorCode.LODGEMENT_WINDOW_CLOSED,
                    "the lodgement window for this shipment has closed",
                    details={
                        "shipment": shipment.reference,
                        "arrived": day_of(shipment.arrival_at, self.repos.session.timezone).isoformat(),
                        "window_days": window,
                        "days_since": days_since,
                    },
                )
        self._guard_licences(declaration, lines)

    def _guard_licences(self, declaration: Declaration, lines: list[DeclarationLine]) -> None:
        """Every restricted line must name a licence this trader holds and may still use."""
        trader = self.repos.traders.get(declaration.trader_id)
        headings = self.repos.tariff.require_many([line.heading_id for line in lines])
        for line in lines:
            heading = headings[line.heading_id]
            if not heading.restricted:
                continue
            licence_ref = line.licence_ref
            if not licence_ref:
                raise DutyloomError(
                    ErrorCode.LICENCE_REQUIRED,
                    f"heading {heading.code} is restricted and the line has no licence reference",
                    details={"line_no": line.line_no, "heading": heading.code},
                )
            licence = self.repos.licences.find(trader.id, heading.id, licence_ref)
            if licence is None:
                raise DutyloomError(
                    ErrorCode.LICENCE_REQUIRED,
                    "the licence reference on this line is not registered for this trader",
                    details={"reference": licence_ref, "heading": heading.code},
                )
            if licence.is_revoked:
                raise DutyloomError(
                    ErrorCode.LICENCE_REQUIRED,
                    "the licence on this line was revoked by the authority",
                    details={"reference": licence_ref, "heading": heading.code},
                )
            if not licence.is_valid_on(self.as_of):
                raise DutyloomError(
                    ErrorCode.LICENCE_EXPIRED,
                    "the licence on this line does not cover the lodgement date",
                    details={"reference": licence_ref, "as_of": self.as_of.isoformat()},
                )

    def readiness(self, declaration_id: str) -> dict[str, object]:
        """Every reason a lodgement would be refused, checked without lodging anything.

        The guards run one at a time and stop at the first refusal, which is right for a
        lodgement and wrong for a desk preparing one: fixing the licence only to be told about
        the credit ceiling costs a second round trip. This runs the same rules as a list, so a
        draft can be brought to the point where lodging it works.
        """
        declaration = self.repos.declarations.get(declaration_id)
        lines = self.repos.declarations.lines(declaration.id)
        trader = self.repos.traders.get(declaration.trader_id)
        shipment = self.repos.shipments.get(declaration.shipment_id)
        checks: list[dict[str, object]] = []
        lodgable = DeclarationState.LODGED in TRANSITIONS[declaration.state]
        checks.append(
            {
                "check": "state",
                "ok": lodgable,
                "detail": (
                    f"{declaration.state.value} can be lodged"
                    if lodgable
                    else f"{declaration.state.value} cannot be lodged"
                ),
            }
        )
        checks.append(
            {"check": "trader", "ok": trader.can_declare, "detail": f"{trader.code} is {trader.status.value}"}
        )
        checks.append(self._credit_check(trader))
        checks.append({"check": "lines", "ok": bool(lines), "detail": f"{len(lines)} line(s)"})
        checks.append(
            {
                "check": "shipment",
                "ok": shipment.status is not ShipmentStatus.CANCELLED,
                "detail": f"{shipment.reference} is {shipment.status.value}",
            }
        )
        window = self.repos.settings.lodgement_window_days()
        if window > 0:
            days_since = (self.as_of - day_of(shipment.arrival_at, self.repos.session.timezone)).days
            checks.append(
                {
                    "check": "window",
                    "ok": days_since <= window,
                    "detail": f"{days_since} day(s) since arrival, window is {window}",
                }
            )
        required = self.repos.settings.required_document_kinds()
        by_heading = self.repos.settings.heading_document_kinds()
        if required or by_heading:
            ok, detail = document_readiness(self._missing_documents(declaration, lines))
            checks.append({"check": "documents", "ok": ok, "detail": detail})
        checks.extend(self._licence_checks(declaration, lines))
        failing = [check for check in checks if not check["ok"]]
        return {
            "declaration": declaration.number,
            "state": declaration.state.value,
            "ready": not failing,
            "checks": checks,
            "failing": len(failing),
        }

    def _missing_documents(self, declaration: Declaration, lines: list[DeclarationLine]) -> list[str]:
        """The document kinds this declaration still needs, the regime's and the headings'.

        A heading can ask for a paper the rest of the book does not, so the two lists are read
        together: the regime's list applies to every declaration, and a heading's list applies
        because a line on the declaration carries that heading. A kind needed twice is named
        once.
        """
        filed = {document.kind for document in self.repos.documents.for_declaration(declaration.id)}
        wanted: list[str] = list(self.repos.settings.required_document_kinds())
        by_heading = self.repos.settings.heading_document_kinds()
        if by_heading:
            headings = self.repos.tariff.require_many([line.heading_id for line in lines]) if lines else {}
            for heading in headings.values():
                wanted.extend(by_heading.get(heading.code, ()))
        return sorted({kind for kind in wanted if kind not in filed})

    def _credit_check(self, trader: Trader) -> dict[str, object]:
        """The ceiling check, as one row of the readiness list."""
        if trader.credit_limit is None:
            return {"check": "credit", "ok": True, "detail": "no ceiling on this trader"}
        exposure = self.repos.assessments.outstanding_total(trader.id)
        return {
            "check": "credit",
            "ok": exposure.cents < trader.credit_limit.cents,
            "detail": f"{trader.code} owes {exposure.format()} of a {trader.credit_limit.format()} ceiling",
        }

    def _licence_checks(
        self, declaration: Declaration, lines: list[DeclarationLine]
    ) -> list[dict[str, object]]:
        """One row per restricted line, saying whether its licence would carry it."""
        rows: list[dict[str, object]] = []
        headings = self.repos.tariff.require_many([line.heading_id for line in lines])
        for line in lines:
            heading = headings[line.heading_id]
            if not heading.restricted:
                continue
            name = f"licence line {line.line_no}"
            reference = line.licence_ref
            if not reference:
                rows.append({"check": name, "ok": False, "detail": f"{heading.code} needs a licence"})
                continue
            licence = self.repos.licences.find(declaration.trader_id, heading.id, reference)
            if licence is None:
                rows.append({"check": name, "ok": False, "detail": f"{reference} is not registered"})
            elif licence.is_revoked:
                rows.append({"check": name, "ok": False, "detail": f"{reference} was revoked"})
            elif not licence.is_valid_on(self.as_of):
                rows.append(
                    {
                        "check": name,
                        "ok": False,
                        "detail": f"{reference} does not cover {self.as_of.isoformat()}",
                    }
                )
            else:
                rows.append({"check": name, "ok": True, "detail": reference})
        return rows
