"""Reserve existing draws while pricing and post only the net change at lodgement."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.duty import DutyOutcome, QuotaDecision, quota_lowers_the_charge
from dutyloom.quantity import Quantity
from dutyloom.spec.assessments import AssessmentLine
from dutyloom.spec.declarations import DeclarationLine
from dutyloom.spec.enums import RateApplied
from dutyloom.spec.programs import Quota
from dutyloom.spec.tariff import Heading
from dutyloom.store.pricing import PricingTerms


@dataclass
class QuotaProjection:
    """One quota the declaration would draw on, and whether there is room for it."""

    quota_id: str
    heading: str
    required: Quantity
    available: Quantity

    @property
    def short(self) -> bool:
        return self.required.milli > self.available.milli

    def to_dict(self) -> dict[str, Any]:
        return {
            "quota": self.quota_id,
            "heading": self.heading,
            "required": self.required.format(),
            "available": self.available.format(),
            "short": self.short,
        }


class QuotaPlan:
    """Keep each line's draw ahead of new demand, even if lines are reordered.

    Previously full-rate units stay full-rate if another declaration frees up
    room. Only additional units compete for the balance of the original period.
    """

    def __init__(
        self,
        terms: PricingTerms,
        headings: dict[str, Heading],
        lines: list[DeclarationLine],
        previous: list[AssessmentLine],
    ) -> None:
        drawn = {row.quota_id for row in previous if row.quota_id is not None}
        self.quotas = terms.quotas(list(headings), drawn)
        self.old = {row.declaration_line_id: row for row in previous}
        self.changes: Counter[str] = Counter()
        self.free: Counter[str] = Counter()
        self.retained: dict[str, int] = {}
        self.extra: dict[str, int] = {}
        self.projections: dict[str, QuotaProjection] = {}
        for row in previous:
            if row.quota_id:
                self.changes[row.quota_id] -= row.quota_quantity.milli
        for line in lines:
            heading = headings[line.heading_id]
            quota = self.quotas.get(heading.id)
            if quota and quota_lowers_the_charge(heading, quota):
                self._reserve(line, heading, quota)

    def _reserve(self, line: DeclarationLine, heading: Heading, quota: Quota) -> None:
        if quota.id not in self.projections:
            available = quota.remaining().milli - self.changes[quota.id]
            self.free[quota.id] = available
            self.projections[quota.id] = QuotaProjection(
                quota.id, heading.code, Quantity.zero(), Quantity(available)
            )
        row = self.projections[quota.id]
        row.required = Quantity(row.required.milli + line.quantity.milli)
        old = self.old.get(line.id)
        retained = 0
        extra = line.quantity.milli
        if old and old.heading_code == heading.code and old.basis is not RateApplied.DE_MINIMIS:
            if old.quota_id == quota.id:
                retained = min(old.quota_quantity.milli, line.quantity.milli)
            extra = max(0, line.quantity.milli - old.quantity.milli)
        self.retained[line.id] = retained
        self.extra[line.id] = extra
        self.free[quota.id] -= retained

    def decision(self, line: DeclarationLine) -> QuotaDecision | None:
        if line.id not in self.retained:
            return None
        quota = self.quotas[line.heading_id]
        allowed = self.retained[line.id] + min(self.extra[line.id], self.free[quota.id])
        return QuotaDecision(quota.id, quota.in_quota_rate, Quantity(allowed))

    def record(self, line: DeclarationLine, outcome: DutyOutcome) -> None:
        if line.id not in self.retained:
            return
        key = self.quotas[line.heading_id].id
        self.free[key] += self.retained[line.id] - outcome.quota_quantity.milli
        self.changes[key] += outcome.quota_quantity.milli

    def post(self, repos: Repos) -> None:
        for key, change in self.changes.items():
            if change > 0:
                repos.quotas.consume(key, Quantity(change))
            elif change < 0:
                repos.quotas.release(key, Quantity(-change))


def release_for_assessment(repos: Repos, assessment_id: str) -> Quantity:
    """Return the quota one assessment consumed, and say how much came back."""
    returned = Quantity.zero()
    for line in repos.assessments.lines(assessment_id):
        if line.quota_id is None or line.quota_quantity.milli <= 0:
            continue
        repos.quotas.release(line.quota_id, line.quota_quantity)
        returned = Quantity(returned.milli + line.quota_quantity.milli)
    return returned
