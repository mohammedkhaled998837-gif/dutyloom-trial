"""Building an assessment from a declaration.

The builder is the only place that turns a declaration into money. It values the
lines, resolves each line's preference and quota position, runs the duty engine,
applies the configured tax and per-line fee, and persists the result as a new
version. Quota consumption happens here too, inside the caller's transaction, so
a rolled-back assessment never eats quota.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from dutyloom.domain.context import Repos
from dutyloom.domain.duty import (
    DutyOutcome,
    PreferenceDecision,
    QuotaDecision,
    compute,
    quota_lowers_the_charge,
)
from dutyloom.domain.quota_ledger import release_for_assessment
from dutyloom.domain.valuation import Valuation, value_declaration
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, total
from dutyloom.quantity import Quantity
from dutyloom.spec.assessments import Assessment, AssessmentTotals
from dutyloom.spec.declarations import Declaration, DeclarationLine
from dutyloom.spec.enums import AssessmentState, RateApplied
from dutyloom.spec.programs import PreferenceProgram
from dutyloom.spec.tariff import Heading
from dutyloom.store.assessments_repo import AssessmentLineDraft
from dutyloom.store.settings_repo import AssessmentSettings


@dataclass(frozen=True)
class LineAssessment:
    """The computed result for one declared line."""

    line: DeclarationLine
    heading: Heading
    customs_value: Money
    outcome: DutyOutcome
    tax: Money

    def to_dict(self) -> dict[str, object]:
        payload = self.line.to_dict()
        payload.update(
            {
                "customs_value_usd": self.customs_value.format(symbol="$"),
                "duty": self.outcome.duty.format(symbol="$"),
                "tax": self.tax.format(symbol="$"),
                "rule": self.outcome.basis.value,
                "rate": self.outcome.rate_bp,
                "note": self.outcome.note,
            }
        )
        return payload


@dataclass(frozen=True)
class AssessmentBuild:
    """The persisted assessment plus everything computed on the way."""

    assessment: Assessment
    lines: tuple[LineAssessment, ...]
    valuation: Valuation
    totals: AssessmentTotals
    notices: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "assessment": self.assessment.to_dict(),
            "totals": self.totals.to_dict(),
            "lines": [line.to_dict() for line in self.lines],
            "notices": self.notices,
        }


@dataclass(frozen=True)
class Quote:
    """What a declaration would be charged, worked out and thrown away.

    A broker is asked "what will this cost" before the goods are lodged, and the answer has to
    come from the same code that will charge it - a second calculator is a second set of rules.
    Nothing here is written: no assessment row, no quota consumed, no plan called off.
    """

    declaration: str
    totals: AssessmentTotals
    lines: tuple[LineAssessment, ...]
    notices: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "declaration": self.declaration,
            "totals": self.totals.to_dict(),
            "lines": [line.to_dict() for line in self.lines],
            "notices": self.notices,
        }


class AssessmentBuilder:
    """Computes and stores one version of a declaration's duty."""

    def __init__(self, repos: Repos, *, as_of: date | None = None) -> None:
        self.repos = repos
        self.as_of = as_of or repos.today()

    def quote(self, declaration: Declaration, lines: list[DeclarationLine]) -> Quote:
        """Work out what the declaration would be charged, without writing anything.

        The same valuation, preference, quota and rate code the real assessment runs, with the
        two side effects switched off: quotas are not consumed, and no assessment version is
        created or superseded. A quote that consumed a quota would take room from the shipment
        it is quoting for.
        """
        if not lines:
            raise DutyloomError(
                ErrorCode.DECLARATION_EMPTY,
                "a declaration needs at least one line before it can be quoted",
                details={"declaration": declaration.number},
            )
        headings = self.repos.tariff.require_many([line.heading_id for line in lines])
        valuation = value_declaration(
            [(line.id, line.extended_value) for line in lines],
            freight=declaration.freight,
            insurance=declaration.insurance,
            other_costs=declaration.other_costs,
            rate_micro=declaration.fx_rate_micro,
        )
        settings = self.repos.settings.assessment_settings()
        notices: list[str] = []
        if settings.tax_rate.basis_points == 0:
            # A tax rate of zero is either the law or nobody has said what it is, and the charge
            # looks the same either way. Saying so at the moment the money is worked out is the
            # only place the reader can still act on it.
            notices.append(
                "no tax rate is set, so the charge carries duty only: `dutyloom config set-tax-rate`"
            )
        computed, _drafts = self._assess_lines(
            lines, headings, valuation, settings, notices, consume_quotas=False
        )
        totals = AssessmentTotals(
            customs_value=total(line.customs_value for line in computed),
            duty=total(line.outcome.duty for line in computed),
            tax=total(line.tax for line in computed),
            fees=Money(settings.fee_per_line.cents * len(computed)),
        )
        return Quote(
            declaration=declaration.number,
            totals=totals,
            lines=tuple(computed),
            notices=notices,
        )

    def build(
        self,
        declaration: Declaration,
        lines: list[DeclarationLine],
        *,
        state: AssessmentState,
        consume_quotas: bool,
        supersede_current: bool = True,
        at: datetime | None = None,
    ) -> AssessmentBuild:
        if not lines:
            raise DutyloomError(
                ErrorCode.DECLARATION_EMPTY,
                "a declaration needs at least one line before it can be assessed",
                details={"declaration": declaration.number},
            )
        headings = self.repos.tariff.require_many([line.heading_id for line in lines])
        valuation = value_declaration(
            [(line.id, line.extended_value) for line in lines],
            freight=declaration.freight,
            insurance=declaration.insurance,
            other_costs=declaration.other_costs,
            rate_micro=declaration.fx_rate_micro,
        )
        settings = self.repos.settings.assessment_settings()
        notices: list[str] = []
        if settings.tax_rate.basis_points == 0:
            # A tax rate of zero is either the law or nobody has said what it is, and the charge
            # looks the same either way. Saying so at the moment the money is worked out is the
            # only place the reader can still act on it.
            notices.append(
                "no tax rate is set, so the charge carries duty only: `dutyloom config set-tax-rate`"
            )
        # The replaced version's quota comes back before the new version is priced, or the
        # amendment reads a heading with no room left and charges the full rate for the same
        # goods (defect 15). The comment below used to say this; the order did not do it.
        current = self.repos.assessments.current_for_declaration(declaration.id)
        replaced = current if (supersede_current and current is not None) else None
        if replaced is not None:
            release_for_assessment(self.repos, replaced.id)
        computed, drafts = self._assess_lines(lines, headings, valuation, settings, notices, consume_quotas)
        totals = AssessmentTotals(
            customs_value=total(line.customs_value for line in computed),
            duty=total(line.outcome.duty for line in computed),
            tax=total(line.tax for line in computed),
            fees=Money(settings.fee_per_line.cents * len(computed)),
        )
        assessment = self.repos.assessments.create(declaration.id, totals, drafts, state=state, at=at)
        if replaced is not None and replaced.id != assessment.id:
            self.repos.assessments.supersede(replaced.id, assessment.id)
            self._call_off_plan(replaced.id, declaration)
        if consume_quotas:
            notices.extend(self._consume(computed))
        return AssessmentBuild(
            assessment=assessment,
            lines=tuple(computed),
            valuation=valuation,
            totals=totals,
            notices=notices,
        )

    def _call_off_plan(self, assessment_id: str, declaration: Declaration) -> None:
        """Cancel a payment plan that scheduled money for a charge that no longer exists.

        An amendment supersedes the version the plan was agreed against. Leave the plan
        open and it keeps a schedule for a charge nobody owes: the forecast counts it, the
        action list chases it, and the broker has to explain a plan for a number that is
        not on the declaration any more. The plan is called off rather than re-pointed,
        because the client agreed to a schedule for an amount that has changed.
        """
        plan = self.repos.plans.find_for_assessment(assessment_id)
        if plan is None or plan.is_cancelled or plan.is_settled:
            return
        self.repos.plans.cancel(
            plan.id,
            reason=f"the charge was reassessed on {declaration.number}; agree a new plan",
        )

    def _assess_lines(
        self,
        lines: list[DeclarationLine],
        headings: dict[str, Heading],
        valuation: Valuation,
        settings: AssessmentSettings,
        notices: list[str],
        consume_quotas: bool,
    ) -> tuple[list[LineAssessment], list[AssessmentLineDraft]]:
        """Assess each line: its preference, its quota, its duty and its tax."""
        computed: list[LineAssessment] = []
        drafts: list[AssessmentLineDraft] = []
        for line in lines:
            heading = headings[line.heading_id]
            line_value = valuation.for_line(line.id)
            preference = self._preference_for(line, heading, notices)
            quota_decision = self._quota_for(heading, consume=consume_quotas)
            outcome = compute(
                heading,
                line_value.customs_value_usd,
                line.quantity,
                preference=preference,
                quota=quota_decision,
            )
            tax = settings.tax_rate.apply(line_value.customs_value_usd + outcome.duty)
            computed.append(
                LineAssessment(
                    line=line,
                    heading=heading,
                    customs_value=line_value.customs_value_usd,
                    outcome=outcome,
                    tax=tax,
                )
            )
            drafts.append(
                AssessmentLineDraft(
                    declaration_line_id=line.id,
                    heading_code=heading.code,
                    description=line.description,
                    quantity_milli=line.quantity.milli,
                    customs_value_cents=line_value.customs_value_usd.cents,
                    duty_cents=outcome.duty.cents,
                    tax_cents=tax.cents,
                    basis=outcome.basis.value,
                    rate_bp=outcome.rate_bp,
                    quota_quantity_milli=outcome.quota_quantity.milli,
                    quota_id=outcome.quota_id,
                    note=outcome.note,
                    licence_ref=line.licence_ref,
                )
            )
        return computed, drafts

    def _preference_for(
        self, line: DeclarationLine, heading: Heading, notices: list[str]
    ) -> PreferenceDecision | None:
        if line.preference_program_id is None:
            return None
        program = self.repos.programs.get(line.preference_program_id)
        problem = self._preference_problem(line.origin_country, line.certificate_ref, heading, program)
        if problem is not None:
            notices.append(f"line {line.line_no}: {problem}")
            return None
        return PreferenceDecision(rate=program.reduced_rate, program_code=program.code)

    def _preference_problem(
        self,
        origin: str,
        certificate_ref: str | None,
        heading: Heading,
        program: PreferenceProgram,
    ) -> str | None:
        """The first reason a line does not qualify for its program, if any."""
        code = program.code
        if not program.active:
            return f"program {code} is not active"
        if not program.is_valid_on(self.as_of):
            return f"program {code} does not cover {self.as_of.isoformat()}"
        if not program.covers_origin(origin):
            return f"origin {origin} is outside {code}"
        if program.requires_certificate and not (certificate_ref or "").strip():
            return f"program {code} needs a certificate reference"
        if program.reduced_rate.basis_points >= heading.ad_valorem_rate.basis_points:
            return f"program {code} does not reduce the rate for this heading"
        return None

    def _quota_for(self, heading: Heading, *, consume: bool) -> QuotaDecision | None:
        if not consume:
            return None
        quota = self.repos.quotas.open_for_heading(heading.id, self.as_of)
        if quota is None:
            return None
        remaining = quota.remaining()
        if remaining.milli == 0:
            return None
        if not quota_lowers_the_charge(heading, quota):
            return None
        return QuotaDecision(quota_id=quota.id, rate=quota.in_quota_rate, available=remaining)

    def _consume(self, computed: list[LineAssessment]) -> list[str]:
        notices: list[str] = []
        for line in computed:
            used = line.outcome.quota_quantity
            quota_id = line.outcome.quota_id
            if quota_id is None or used.milli == 0:
                notices.extend(self._unclaimed_quota(line))
                continue
            self.repos.quotas.consume(quota_id, used)
            notices.append(f"line {line.line.line_no}: {used.format()} charged inside quota {quota_id}")
            short = line.line.quantity.milli - used.milli
            if short > 0:
                # The quota ran out partway down the line: the rest is charged at the heading's
                # own rate, and the reader has to know which part of the line that was.
                notices.append(
                    f"line {line.line.line_no}: {Quantity(short).format()} of the line fell outside "
                    "the quota and was charged at the full rate"
                )
        return notices

    def _unclaimed_quota(self, line: LineAssessment) -> list[str]:
        """Say so when a line paid the full rate beside a quota it could have claimed.

        A quota on the heading is the difference between the reduced rate and the full one, and a
        line that did not claim it paid more than it had to. Nothing refused the lodgement - the
        quota was simply not used - so the only place the desk can learn it is here.
        """
        quota = self.repos.quotas.open_for_heading(line.line.heading_id, self.as_of)
        remaining = quota.remaining() if quota is not None else None
        if quota is None or remaining is None or remaining.milli <= 0:
            return []
        heading = self.repos.tariff.get(line.line.heading_id).code
        return [
            f"line {line.line.line_no}: an open quota covers {heading} with "
            f"{remaining.format()} left and this line did not claim it"
        ]


def summarise_rules(computed: list[LineAssessment]) -> dict[str, int]:
    """Count how many lines each rule decided, for the CLI summary line."""
    counts: dict[str, int] = {}
    for line in computed:
        key = line.outcome.basis.value
        counts[key] = counts.get(key, 0) + 1
    return counts


def exempt_lines(computed: list[LineAssessment]) -> list[LineAssessment]:
    """The lines that paid no duty at all."""
    return [line for line in computed if line.outcome.basis is RateApplied.EXEMPT]
