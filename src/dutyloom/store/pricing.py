"""The schedule known when a declaration first went in.

The instant selects the terms for backdated paperwork. The revision excludes
later entries even when two writes share an instant or the desk clock moves back.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import date, datetime

from dutyloom.clock import day_of, format_instant, parse_day
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.spec.common import instant_of, optional_text_of, text_of
from dutyloom.spec.enums import QuotaState
from dutyloom.spec.programs import PreferenceProgram, Quota
from dutyloom.spec.tariff import Heading
from dutyloom.store.db import Session
from dutyloom.store.settings_repo import FEE_PER_LINE_KEY, TAX_RATE_KEY, AssessmentSettings


@dataclass
class PricingTerms:
    session: Session
    instant: datetime
    day: date
    revision: int
    notices: list[str] = field(default_factory=list)
    legacy_inputs: str | None = None

    @classmethod
    def current(cls, session: Session, at: datetime, day: date) -> PricingTerms:
        revision = session.count("SELECT COALESCE(MAX(revision), 0) FROM pricing_terms")
        return cls(session, at, day, revision)

    @classmethod
    def for_declaration(cls, session: Session, declaration_id: str, at: datetime, day: date) -> PricingTerms:
        first = session.query_one(
            "SELECT created_at, terms_day, terms_revision FROM assessments "
            "WHERE declaration_id = ? AND version = 1",
            (declaration_id,),
        )
        if first is None:
            return cls.current(session, at, day)
        instant = instant_of(first, "created_at")
        recorded = optional_text_of(first, "terms_day")
        original_day = parse_day(recorded) if recorded else day_of(instant, session.timezone)
        terms = cls(session, instant, original_day, int(first["terms_revision"]))
        if recorded is None:
            terms.notices.append(
                "Terms before migration are unknown. The first available schedule is the migration snapshot."
            )
            # A word edit can keep the billed amounts even when the old rates are unknowable.
            terms.legacy_inputs = session.scalar(
                "SELECT a.legacy_inputs FROM assessments a JOIN declaration_pricing_inputs p "
                "ON p.id = a.declaration_id WHERE a.declaration_id = ? AND a.state = 'final' "
                "AND a.superseded_by IS NULL AND a.legacy_inputs = p.inputs",
                (declaration_id,),
            )
        return terms

    def _read(self, kind: str, subjects: list[str]) -> dict[str, str]:
        """Use the first entry for paperwork predating the start of the desk's records."""
        if not subjects:
            return {}
        stamp = format_instant(self.instant)
        rows = self.session.query(
            """
            WITH ranked AS (
                SELECT subject, terms, effective_from, ROW_NUMBER() OVER (
                    PARTITION BY subject ORDER BY
                        CASE WHEN effective_from > ? THEN 1 ELSE 0 END,
                        CASE WHEN effective_from <= ? THEN effective_from END DESC,
                        CASE WHEN effective_from > ? THEN revision END ASC, revision DESC
                ) AS choice
                FROM pricing_terms WHERE kind = ? AND revision < ?
                  AND subject IN (SELECT value FROM json_each(?))
            )
            SELECT subject, terms, effective_from FROM ranked WHERE choice = 1
            """,
            (stamp, stamp, stamp, kind, self.revision + 1, json.dumps(subjects)),
        )
        found: dict[str, str] = {}
        for row in rows:
            subject = text_of(row, "subject")
            start = optional_text_of(row, "effective_from")
            if start is not None and start > stamp:
                self.notices.append(
                    f"The filing predates the history for {subject}. Using the first recorded terms."
                )
            found[subject] = text_of(row, "terms")
        return found

    def headings(self, ids: list[str]) -> dict[str, Heading]:
        entries = self._read("headings", ids)
        missing = sorted(set(ids) - entries.keys())
        if missing:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no terms for this heading at first lodgement",
                details={"missing": missing},
            )
        return {key: Heading.from_row(json.loads(value)) for key, value in entries.items()}

    def settings(self) -> AssessmentSettings:
        entries = self._read("settings", [TAX_RATE_KEY, FEE_PER_LINE_KEY])
        return AssessmentSettings(
            Rate(int(entries.get(TAX_RATE_KEY, "0"))), Money(int(entries.get(FEE_PER_LINE_KEY, "0")))
        )

    def program(self, program_id: str) -> PreferenceProgram:
        data = self._read("preference_programs", [program_id]).get(program_id)
        if data is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "no terms for this program at first lodgement")
        return PreferenceProgram.from_row(json.loads(data))

    def quotas(self, heading_ids: list[str], drawn: set[str]) -> dict[str, Quota]:
        """The period and rate are historical. Only the room still free is live."""
        rows = self.session.query(
            "SELECT id, used_milli FROM quotas WHERE heading_id IN (SELECT value FROM json_each(?))",
            (json.dumps(heading_ids),),
        )
        used = {text_of(row, "id"): int(row["used_milli"]) for row in rows}
        result: dict[str, Quota] = {}
        for key, value in self._read("quotas", list(used)).items():
            quota = Quota.from_row(json.loads(value))
            if key not in drawn and (
                quota.state is QuotaState.CLOSED
                or not quota.period.contains(self.day)
                or used[key] >= quota.limit_quantity.milli
            ):
                continue
            previous = result.get(quota.heading_id)
            # An existing draw takes precedence even when another period overlaps.
            if (
                previous is None
                or key in drawn
                or (previous.id not in drawn and quota.period.start > previous.period.start)
            ):
                result[quota.heading_id] = replace(quota, used_quantity=Quantity(used[key]))
        return result
