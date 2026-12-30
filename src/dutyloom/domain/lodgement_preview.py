"""What lodging this declaration would do, without doing it.

Lodging is the point of no return: it computes the charge, consumes quota and puts a number
against the authority. A broker wants to see that before it happens - the checks that would
refuse it, the charge that would be raised and the quota it would eat - and none of that needs a
write.

Three questions, in the order the lodge answers them:

* would it go through at all, which is the readiness list the lodge guards with;
* what would it be charged, which is the same quote the builder already produces;
* what quota would it consume, which is each line's quantity against the quota open for its
  heading today, shown as a projection rather than a reservation.

Nothing here posts, reserves or consumes: the numbers are read from the same rules the lodge
uses, so a preview that says the quota is short is the answer the lodge would give.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.duty import quota_lowers_the_charge
from dutyloom.quantity import Quantity
from dutyloom.spec.declarations import Declaration, DeclarationLine
from dutyloom.spec.enums import DeclarationState

__all__ = ["LodgementPreview", "QuotaProjection"]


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


@dataclass
class Preview:
    """Everything the lodge would decide, decided without writing."""

    declaration: str
    ready: bool
    checks: dict[str, Any]
    charge: dict[str, Any]
    quota: list[QuotaProjection] = field(default_factory=list)

    @property
    def quota_short(self) -> bool:
        return any(row.short for row in self.quota)

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            # Whether the lodge would go through is the checks and nothing else. A quota that is
            # short is not a refusal: the assessment charges the part that fits inside the quota
            # and the rest at the heading's own rate, so the preview reports it as a warning
            # (`quota_short`) rather than promising a refusal the lodge never gives.
            "would_lodge": self.ready,
            "ready": self.ready,
            "checks": self.checks,
            "charge": self.charge,
            "quota": [row.to_dict() for row in self.quota],
            "quota_short": self.quota_short,
        }


class LodgementPreview:
    """Reads what lodging a draft would do."""

    def __init__(self, repos: Repos, *, as_of: date | None = None) -> None:
        self.repos = repos
        self.as_of = as_of or repos.today()

    def preview(self, declaration_id: str, *, at: datetime | None = None) -> Preview:
        """The checks, the charge and the quota impact, in that order."""
        declaration = self.repos.declarations.get(declaration_id)
        if at is not None:
            return LodgementPreview(self.repos, as_of=day_of(at, self.repos.session.timezone))._preview_at(
                declaration, at
            )
        return self._preview_at(declaration, self.repos.session.clock.now())

    def _preview_at(self, declaration: Declaration, at: datetime) -> Preview:
        service = DeclarationService(self.repos, as_of=self.as_of)
        # The same rule the lodge keeps, asked the same way: an amended declaration can be
        # lodged again, so its preview has to be answered rather than refused.
        service.require_transition(declaration, DeclarationState.LODGED)
        checks = service.checks(declaration.id)
        lines = self.repos.declarations.lines(declaration.id)
        # A draft with no lines has no charge to quote, and the quote refuses to invent one. The
        # checks already say the line is missing, so the preview answers that instead of raising:
        # a preview that raises tells the broker less than the refusal the lodge gives.
        charge = service.preview(declaration.id, at=at) if lines else None
        return Preview(
            declaration=declaration.number,
            ready=checks.ready,
            checks=checks.to_dict(),
            charge=charge.to_dict() if charge is not None else {},
            quota=self._quota(lines),
        )

    def _quota(self, lines: list[DeclarationLine]) -> list[QuotaProjection]:
        """Each quota the lines would draw on, with the room left in it today."""
        wanted: dict[str, Quantity] = {}
        headings: dict[str, str] = {}
        for line in lines:
            quota = self.repos.quotas.open_for_heading(line.heading_id, self.as_of)
            if quota is None:
                continue
            heading = self.repos.tariff.get(line.heading_id)
            if not quota_lowers_the_charge(heading, quota):
                continue
            headings[quota.id] = line.heading_id
            previous = wanted[quota.id].milli if quota.id in wanted else 0
            wanted[quota.id] = Quantity(previous + line.quantity.milli)
        rows: list[QuotaProjection] = []
        for quota_id, required in wanted.items():
            quota = self.repos.quotas.get(quota_id)
            available = Quantity(quota.limit_quantity.milli - quota.used_quantity.milli)
            heading = self.repos.tariff.get(headings[quota_id])
            rows.append(
                QuotaProjection(
                    quota_id=quota_id,
                    heading=heading.code,
                    required=required,
                    available=Quantity(max(0, available.milli)),
                )
            )
        rows.sort(key=lambda row: row.heading)
        return rows
