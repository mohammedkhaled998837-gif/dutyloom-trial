"""Reading a licence, and extending one when the authority reissues it.

A licence is a dated permission: the authority issues it for a period, and when the trader
renews it the period moves. Extending is not the same act as shortening - a shorter licence is
a different permission, not this one moved - so an extension that would move the end backwards
is refused here rather than quietly recorded as a renewal.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.validation import (
    require_extension,
    require_horizon,
    require_period,
    require_reason,
    require_reference,
)
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.spec.common import int_of, text_of
from dutyloom.spec.licences import Licence, LicenceDraft, duplicate_reference


@dataclass(frozen=True)
class LicenceFile:
    """One licence with the trader and heading it names, and how long it has left."""

    licence: Licence
    trader: str
    heading: str
    days_left: int
    renews_reference: str | None = None

    @property
    def expired(self) -> bool:
        return self.days_left < 0

    @property
    def usable(self) -> bool:
        """Still a permission: not expired and not revoked."""
        return not self.expired and not self.licence.is_revoked

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.licence.to_dict(),
            "trader": self.trader,
            "heading": self.heading,
            "days_left": self.days_left,
            "expired": self.expired,
            "revoked": self.licence.is_revoked,
            "usable": self.usable,
            "renewed_from": self.renews_reference,
        }


class LicenceService:
    """Reads licences and moves their validity forward."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def today(self) -> date:
        return self.repos.today()

    def file_for(self, licence_id: str) -> LicenceFile:
        licence = self.repos.licences.get(licence_id)
        heading = self.repos.tariff.get(licence.heading_id)
        return LicenceFile(
            licence=licence,
            trader=self.repos.traders.get(licence.trader_id).code,
            heading=heading.code,
            days_left=licence.days_left(self.today()),
            renews_reference=(
                self.repos.licences.get(licence.renews_id).reference if licence.renews_id else None
            ),
        )

    def revoke(self, licence_id: str, *, reason: str) -> LicenceFile:
        """Record that the authority took the licence back before its period ended.

        A revoked licence is not an expired one: the dates still say it was valid, and anything that
        reads only the dates - a line already written, a report of what the trader holds - keeps
        believing it. The reason is required because a revocation is somebody else's decision and the
        broker will be asked why.
        """
        note = require_reason(
            reason,
            message="revoking a licence needs the reason the authority gave",
            **{"licence": licence_id},
        )
        licence = self.repos.licences.get(licence_id)
        if licence.is_revoked:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this licence was already revoked",
                details={"licence": licence_id},
            )
        self.repos.licences.revoke(licence_id, reason=note, at=self.repos.session.clock.now())
        return self.file_for(licence_id)

    def usage(self, licence_id: str, *, limit: int | None = None) -> dict[str, object]:
        """One licence with the declarations that cleared under it, newest first.

        The licence report says what a licence carried; this says which declarations carried it.
        A desk renewing a licence is asked what it was used for, and the answer is the assessed
        lines that name it - not the lines that name it today, which may have been amended since.
        """
        file = self.file_for(licence_id)
        rows = self.repos.assessments.lines_for_licence(file.licence.reference, limit=limit)
        duty = Money(sum(int_of(row, "duty_cents") for row in rows))
        return {
            **file.to_dict(),
            "declarations_listed": len({text_of(row, "declaration") for row in rows}),
            "duty_listed": duty.format(symbol="$"),
            "lines": [
                {
                    "declaration": row["declaration"],
                    "declaration_state": row["declaration_state"],
                    "heading": row["heading_code"],
                    "quantity": Quantity(int_of(row, "quantity_milli")).format(),
                    "duty": Money(int_of(row, "duty_cents")).format(symbol="$"),
                    "assessed_at": row["assessed_at"],
                }
                for row in rows
            ],
        }

    def find(self, text: str, *, limit: int | None = None) -> dict[str, object]:
        """Licences matching what the caller said, with what each is good for today.

        A licence is quoted by its reference on the phone, but the caller may only know the
        authority, the heading or the trader, so the search reads all four. Each row answers the
        two questions the desk asks next: is it good today, and has anything been lodged under
        it - because a licence with no use behind it is the one the renewal case is about.
        """
        needle = text.strip()
        if not needle:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "give something to search for: a reference, an authority, a heading or a trader",
            )
        today = self.today()
        rows = []
        for raw in self.repos.licences.search(needle, limit=limit):
            licence = self.repos.licences.get(text_of(raw, "id"))
            revoked = licence.revoked_at is not None
            used = self.repos.assessments.lines_for_licence(licence.reference, limit=None)
            rows.append(
                {
                    "id": licence.id,
                    "licence": licence.reference,
                    "trader": text_of(raw, "trader"),
                    "heading": text_of(raw, "heading"),
                    "authority": licence.authority,
                    "valid_from": licence.period.start.isoformat(),
                    "valid_to": licence.period.end.isoformat(),
                    "valid_today": licence.is_valid_on(today) and not revoked,
                    "days_left": licence.days_left(today),
                    "revoked": revoked,
                    "lines_lodged": len(used),
                    "declarations_lodged": len({text_of(row, "declaration") for row in used}),
                }
            )
        return {"query": needle, "found": len(rows), "rows": rows}

    def expiring(self, *, within_days: int) -> list[LicenceFile]:
        """Licences that lapse within the given number of days, soonest first.

        A licence is the only thing that makes a restricted heading clearable, so a desk wants
        the list of what stops and when, far enough ahead to start the application. Ones that
        have already lapsed are included with a negative count: they are the most urgent, not
        the least.
        """
        require_horizon(within_days, field="within_days")
        horizon = self.today() + timedelta(days=within_days)
        return [self.file_for(licence.id) for licence in self.repos.licences.expiring(on_or_before=horizon)]

    def renew(self, licence_id: str, *, reference: str, valid_from: str, valid_to: str) -> LicenceFile:
        """Issue the licence again on a new reference when the authority reissues it.

        A renewal is the authority's new paper, not an edit to the old one: it carries its own
        reference and its own period, and it points back at what it replaces so the file can show
        that this trader held the heading before. Extending the old row instead would rewrite a
        document that was issued to somebody and, on a reissue that starts later than the old
        period ends, would leave a gap the old row claims to cover.

        A revoked licence is not renewed: the authority took it back, and the answer to that is a
        fresh application, not a continuation under a new number.
        """
        licence = self.repos.licences.get(licence_id)
        if licence.is_revoked:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this licence was revoked; a revocation is answered with a new application",
                details={"licence": licence.reference},
            )
        clean = require_reference(reference, field="licence reference")
        if self.repos.licences.find(licence.trader_id, licence.heading_id, clean) is not None:
            raise duplicate_reference(clean)
        period = require_period(valid_from, valid_to)
        if period.start <= licence.period.start:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a renewal starts after the licence it replaces",
                details={
                    "current": licence.period.start.isoformat(),
                    "requested": period.start.isoformat(),
                },
            )
        if period.end <= licence.period.end:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a renewal has to outlast the licence it replaces",
                details={
                    "current": licence.period.end.isoformat(),
                    "requested": period.end.isoformat(),
                },
            )
        created = self.repos.licences.create(
            LicenceDraft(
                trader_id=licence.trader_id,
                heading_id=licence.heading_id,
                authority=licence.authority,
                reference=clean,
                period=period,
                renews_id=licence.id,
            )
        )
        self.repos.session.record(
            "licence",
            created.id,
            "renew",
            {"renews": licence.reference, "valid_from": period.start.isoformat()},
        )
        return self.file_for(created.id)

    def extend(self, licence_id: str, *, valid_to: str) -> LicenceFile:
        """Move a licence's last day forward when the authority reissues it."""
        licence = self.repos.licences.get(licence_id)
        period = require_period(licence.period.start.isoformat(), valid_to)
        require_extension(licence.period.end, period.end, field=licence_id, subject="licence")
        self.repos.licences.set_period(licence_id, period)
        return self.file_for(licence_id)


__all__ = ["LicenceFile", "LicenceService"]
