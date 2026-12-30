"""Reading a declaration: its lines with their charges, its value, its history.

Split out of :mod:`dutyloom.domain.declarations` when that module passed the size a
reviewer can hold. Nothing here changes a declaration: every method answers a question a
broker asks about one - what was each line charged, how was the value built, what did an
amendment move, where has this declaration been, how long has it been held, and where does
it stand now - and they are read together because they are the same declaration seen from
different sides.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.declaration_guards import TRANSITIONS, DeclarationGuards
from dutyloom.domain.valuation import value_declaration
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger.balances import balance_for
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.spec.common import int_of, text_of
from dutyloom.spec.declarations import Declaration
from dutyloom.store.audit_repo import AuditFilter

__all__ = ["DeclarationViews"]


class DeclarationViews(DeclarationGuards):
    """The read half of the declaration service, mixed into ``DeclarationService``."""

    def lines_with_charges(self, declaration_id: str) -> dict[str, object]:
        """Each line with what it was charged, where the declaration has been assessed.

        The line list on the declaration is what was entered; the charge is what the assessment
        made of it, with the rule that produced it. A trader checking one line - the one they
        disagree about - wants both in the same row, and a line added after the last assessment
        shows its declared value with no charge yet rather than a wrong one.
        """
        declaration = self.repos.declarations.get(declaration_id)
        lines = self.repos.declarations.lines(declaration.id)
        assessment = self.repos.assessments.current_for_declaration(declaration.id)
        charged = (
            {line.declaration_line_id: line for line in self.repos.assessments.lines(assessment.id)}
            if assessment is not None
            else {}
        )
        rows = []
        for line in lines:
            heading = self.repos.tariff.get(line.heading_id)
            assessed = charged.get(line.id)
            rows.append(
                {
                    "line_no": line.line_no,
                    "heading": heading.code,
                    "description": line.description,
                    "quantity": line.quantity.format(),
                    "unit_price": line.unit_price.invoice(declaration.currency),
                    "extended_value": line.extended_value.invoice(declaration.currency),
                    "origin": line.origin_country,
                    "duty": assessed.duty.format(symbol="$") if assessed else None,
                    "tax": assessed.tax.format(symbol="$") if assessed else None,
                    "rate": Rate(assessed.rate_bp).format() if assessed else None,
                    "basis": assessed.basis.value if assessed else None,
                }
            )
        return {
            "declaration": declaration.number,
            "state": declaration.state.value,
            "assessed": assessment is not None,
            "lines": len(rows),
            "rows": rows,
        }

    def valuation(self, declaration_id: str) -> dict[str, object]:
        """How the customs value of a declaration was built, line by line.

        A trader looking at a bill asks why the value is higher than the invoice, and the answer
        is the freight and insurance apportioned across the lines - which is the part nobody can
        see from the invoice alone. Each line carries its own goods value, its share of the costs
        and the customs value that came out, with the declaration's own costs beside them.
        """
        declaration = self.repos.declarations.get(declaration_id)
        lines = self.repos.declarations.lines(declaration.id)
        if not lines:
            raise DutyloomError(
                ErrorCode.DECLARATION_EMPTY,
                "a declaration needs a line before its value can be read",
                details={"number": declaration.number},
            )
        valued = value_declaration(
            [(line.id, line.extended_value) for line in lines],
            freight=declaration.freight,
            insurance=declaration.insurance,
            other_costs=declaration.other_costs,
            rate_micro=declaration.fx_rate_micro,
        )
        rows = []
        for line in lines:
            share = valued.for_line(line.id)
            rows.append(
                {
                    "line_no": line.line_no,
                    "description": line.description,
                    "extended_value": share.extended_value.invoice(declaration.currency),
                    "goods_value_usd": share.goods_value_usd.format(symbol="$"),
                    "apportioned_costs_usd": share.apportioned_costs_usd.format(symbol="$"),
                    "customs_value_usd": share.customs_value_usd.format(symbol="$"),
                }
            )
        return {
            "declaration": declaration.number,
            "currency": declaration.currency,
            "freight": declaration.freight.invoice(declaration.currency),
            "insurance": declaration.insurance.invoice(declaration.currency),
            "other_costs": declaration.other_costs.invoice(declaration.currency),
            "goods_total_usd": valued.goods_total_usd.format(symbol="$"),
            "costs_total_usd": valued.costs_total_usd.format(symbol="$"),
            "customs_value_usd": valued.customs_value_usd.format(symbol="$"),
            "rows": rows,
        }

    def duplicates(self, *, limit: int | None = None) -> dict[str, object]:
        """Declarations that look like the same goods declared twice, worst first.

        The most expensive mistake in a customs file is a charge paid twice, and it does not
        announce itself: the ledger simply owes more than the goods are worth. The pattern is
        narrow on purpose - one shipment, one trader, the same assessed total, both live - so a
        row here is worth a look rather than a report of noise.
        """
        groups = self.repos.declarations.duplicate_groups(limit=limit)
        rows = [
            {
                "shipment": row["shipment"],
                "trader": row["trader"],
                "total": Money(int_of(row, "total_cents")).format(symbol="$"),
                "declarations": int_of(row, "declarations"),
                "numbers": text_of(row, "numbers").split(","),
            }
            for row in groups
        ]
        return {
            "groups": len(rows),
            "declarations": sum(int_of(row, "declarations") for row in rows),
            "rows": rows,
        }

    def compare(
        self, declaration_id: str, *, before: int | None = None, after: int | None = None
    ) -> dict[str, object]:
        """What an amendment changed, line by line and in the total.

        An amendment is the moment a trader's bill moves, and "it went up" is not an answer:
        the question is which line moved and by how much, because that is what the trader will
        check against their own paperwork. Versions are compared by heading and description,
        the two things a line keeps across an amendment, and a line only on one side counts as
        a change from zero.
        """
        declaration = self.repos.declarations.get(declaration_id)
        versions = self.repos.assessments.versions(declaration.id)
        if len(versions) < 2:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this declaration has only one assessment, so there is nothing to compare",
                details={"declaration": declaration.number, "versions": len(versions)},
            )
        by_number = {version.version: version for version in versions}
        target_after = by_number.get(after) if after is not None else versions[-1]
        target_before = by_number.get(before) if before is not None else versions[-2]
        if target_before is None or target_after is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no assessment with that version number",
                details={"declaration": declaration.number, "versions": sorted(by_number)},
            )
        if target_before.version >= target_after.version:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "the versions to compare are the wrong way round",
                details={"before": target_before.version, "after": target_after.version},
            )

        def keyed(assessment_id: str) -> dict[tuple[str, str], Money]:
            rows: dict[tuple[str, str], Money] = {}
            for line in self.repos.assessments.lines(assessment_id):
                key = (line.heading_code, line.description)
                rows[key] = rows.get(key, Money.zero()) + line.duty
            return rows

        old = keyed(target_before.id)
        new = keyed(target_after.id)
        changes = []
        for key in sorted(set(old) | set(new)):
            was = old.get(key, Money.zero())
            now = new.get(key, Money.zero())
            if was.cents == now.cents:
                continue
            changes.append(
                {
                    "heading": key[0],
                    "description": key[1],
                    "before": was.format(symbol="$"),
                    "after": now.format(symbol="$"),
                    "change": Money(now.cents - was.cents).format(symbol="$"),
                }
            )
        return {
            "declaration": declaration.number,
            "before_version": target_before.version,
            "after_version": target_after.version,
            "before_total": target_before.total.format(symbol="$"),
            "after_total": target_after.total.format(symbol="$"),
            "change": Money(target_after.total.cents - target_before.total.cents).format(symbol="$"),
            "changes": changes,
            "changed_lines": len(changes),
        }

    def history(self, declaration_id: str, *, limit: int | None = None) -> dict[str, object]:
        """Everything that happened to one declaration, oldest first.

        The state on a declaration says where it is, not how it got there: an assessment that
        was superseded, a hold that was lifted, a waiver granted and revoked. Reading the audit
        trail beside the assessment versions answers the question a trader asks when they
        dispute a figure - what changed, when, and in what order.
        """
        declaration = self.repos.declarations.get(declaration_id)
        events = self.repos.audit.all(
            AuditFilter(entity="declaration", entity_id=declaration.id, limit=limit)
        )
        versions = self.repos.assessments.versions(declaration.id)
        return {
            "declaration": declaration.number,
            "state": declaration.state.value,
            "trader": self.repos.traders.get(declaration.trader_id).code,
            "versions": [
                {
                    "version": version.version,
                    "reason": version.reason,
                    "state": version.state.value,
                    "total": version.total.format(symbol="$"),
                    "superseded_by": version.superseded_by,
                    "created_at": version.created_at.isoformat(),
                }
                for version in versions
            ],
            "events": [
                {
                    "at": event.at.isoformat(),
                    "action": event.action,
                    "actor": event.actor,
                }
                for event in sorted(events, key=lambda item: item.at)
            ],
            "event_count": len(events),
        }

    def hold_deadline(self, declaration: Declaration) -> date | None:
        """The day a hold should have been reviewed by, or None when it is not held."""
        if declaration.held_at is None:
            return None
        held_on = day_of(declaration.held_at, self.repos.session.timezone)
        return held_on + timedelta(days=self.repos.settings.hold_review_days())

    def hold_overdue_days(self, declaration: Declaration) -> int:
        """Days past the review deadline, zero while the hold is still inside it."""
        deadline = self.hold_deadline(declaration)
        if deadline is None:
            return 0
        today = self.repos.today()
        return max(0, (today - deadline).days)

    def find(self, text: str, *, limit: int | None = None) -> dict[str, object]:
        """Find declarations by anything written on the paper in front of the broker.

        The number is the obvious key, and it is the one that is missing when somebody rings
        about "the laptops from SHP-1": the search reads the number, the notes, the shipment
        reference, the trader code and the line descriptions and references, and each row says
        which of those matched so the desk knows why it is looking at this declaration.
        """
        needle = text.strip()
        if not needle:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "give something to search for: a number, a description or a reference",
            )
        rows = []
        for raw in self.repos.declarations.search(needle, limit=limit):
            matched: list[str] = []
            for field, value in (
                ("number", raw["number"]),
                ("notes", raw["notes"]),
                ("shipment", raw["shipment"]),
                ("trader", raw["trader"]),
                ("line", raw["matched_line"]),
                ("licence", raw["matched_licence"]),
            ):
                if value is not None and needle.lower() in str(value).lower():
                    matched.append(field)
            rows.append(
                {
                    "declaration": text_of(raw, "number"),
                    "state": text_of(raw, "state"),
                    "trader": text_of(raw, "trader"),
                    "shipment": text_of(raw, "shipment"),
                    "matched": matched,
                }
            )
        return {"query": needle, "found": len(rows), "rows": rows}

    def summary(self, declaration_id: str) -> dict[str, Any]:
        """Where one declaration stands, on a single screen.

        A broker on the phone with a trader is asked one question - where does this
        declaration stand - and the answer is five facts that live in five places: the state,
        the goods, the charge, what has been paid against it, and whether an inspection is
        holding it. Reading them one command at a time is how a broker answers with the wrong
        number. The outstanding is the ledger's, not a subtraction done here, and the deadline
        is the hold's own rule.
        """
        declaration = self.repos.declarations.get(declaration_id)
        trader = self.repos.traders.get(declaration.trader_id)
        shipment = self.repos.shipments.get(declaration.shipment_id)
        lines = self.repos.declarations.lines(declaration.id)
        assessment = self.repos.assessments.current_for_declaration(declaration.id)
        quantity = Quantity.zero()
        goods = Money.zero()
        for line in lines:
            quantity = quantity + line.quantity
            goods = goods + line.extended_value
        balance = balance_for(self.repos, assessment) if assessment is not None else None
        deadline = self.hold_deadline(declaration)
        return {
            "declaration": declaration.number,
            "state": declaration.state.value,
            "trader": trader.code,
            "shipment": shipment.reference,
            "currency": declaration.currency,
            "lines": len(lines),
            "quantity": quantity.format(),
            "goods_value": goods.format(symbol="$"),
            "assessed": assessment is not None,
            "duty": assessment.duty.format(symbol="$") if assessment else None,
            "tax": assessment.tax.format(symbol="$") if assessment else None,
            "fees": assessment.fees.format(symbol="$") if assessment else None,
            "total": assessment.total.format(symbol="$") if assessment else None,
            "paid": balance.paid.format(symbol="$") if balance else "$0.00",
            "refunded": balance.refunded.format(symbol="$") if balance else "$0.00",
            "written_off": balance.written_off.format(symbol="$") if balance else "$0.00",
            "outstanding": balance.outstanding.format(symbol="$") if balance else "$0.00",
            "held": declaration.is_held,
            "hold_reason": declaration.hold_reason,
            "hold_deadline": deadline.isoformat() if deadline else None,
            "hold_overdue_days": self.hold_overdue_days(declaration),
            "next": sorted(state.value for state in TRANSITIONS[declaration.state]),
        }
