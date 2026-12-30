"""Reading a quota, and extending one when the authority moves its period.

A quota is a ceiling on a reduced rate inside a period, and the period is the part the authority
moves: an extension is a new end date on the same ceiling, not a second quota. Opening a second one
would leave the first's usage in the old period and the trader's room split across two rows, which
is how a heading runs out twice.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.validation import require_extension, require_period, require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.spec.common import int_of
from dutyloom.spec.enums import QuotaState
from dutyloom.spec.programs import Quota


@dataclass(frozen=True)
class QuotaFile:
    """One quota with its heading, its room and the days it has left."""

    quota: Quota
    heading: str
    days_left: int

    @property
    def remaining(self) -> Quantity:
        return self.quota.remaining()

    @property
    def exhausted(self) -> bool:
        return self.remaining.milli == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.quota.to_dict(),
            "heading": self.heading,
            "remaining": self.remaining.format(),
            "exhausted": self.exhausted,
            "days_left": self.days_left,
        }


class QuotaService:
    """Reads quotas and moves their period forward."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def today(self) -> date:
        return self.repos.today()

    def file_for(self, quota_id: str) -> QuotaFile:
        quota = self.repos.quotas.get(quota_id)
        heading = self.repos.tariff.get(quota.heading_id)
        return QuotaFile(
            quota=quota,
            heading=heading.code,
            days_left=max(0, (quota.period.end - self.today()).days),
        )

    def usage(self, quota_id: str, *, limit: int | None = None) -> dict[str, object]:
        """One quota with the declarations that took room off it, newest first.

        The utilisation report says how much of a quota is gone; this says who took it. A desk
        arguing with a trader about a heading that ran out needs the second question answered,
        and the answer is the assessed lines that carry the quota id - not the quota's own
        used quantity, which is a single number with no names in it.
        """
        file = self.file_for(quota_id)
        rows = self.repos.quotas.usage(quota_id, limit=limit)
        taken = Quantity(sum(int_of(row, "quantity_milli") for row in rows))
        return {
            **file.to_dict(),
            "consumed_by_listed": taken.format(),
            "lines": [
                {
                    "declaration": row["declaration"],
                    "declaration_state": row["declaration_state"],
                    "trader": row["trader"],
                    "heading": row["heading_code"],
                    "quantity": Quantity(int_of(row, "quantity_milli")).format(),
                    "duty": Money(int_of(row, "duty_cents")).format(symbol="$"),
                    "assessed_at": row["assessed_at"],
                }
                for row in rows
            ],
        }

    def reopen(self, quota_id: str, *, reason: str) -> QuotaFile:
        """Open a closed quota again when it was shut by mistake or the authority reinstated it.

        Closing a quota stops new lines using it, and the close is usually right: the period is
        over or the ceiling is spent. It is sometimes wrong - a quota closed against the wrong
        heading, or one the authority reinstated after a suspension - and without a way back the
        only cure is a second quota for the same heading, which splits the usage across two rows
        and makes the utilisation report read half the story.

        A quota whose period has already ended is not reopened: the ceiling belongs to a period,
        and opening it again would claim room for goods entered after it closed.
        """
        note = require_reason(
            reason,
            message="reopening a quota needs a reason: it stays on the audit trail",
            **{"quota": quota_id},
        )
        quota = self.repos.quotas.get(quota_id)
        if quota.state is not QuotaState.CLOSED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this quota is already open",
                details={"quota": quota_id, "state": quota.state.value},
            )
        if quota.period.end < self.today():
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "the quota's period has ended; open a quota for the new period instead",
                details={"quota": quota_id, "period_end": quota.period.end.isoformat()},
            )
        reopened = self.repos.quotas.reopen(quota.id)
        self.repos.session.record(
            "quota", quota.id, "reopen", {"reason": note, "state": reopened.state.value}
        )
        return self.file_for(quota.id)

    def release(self, quota_id: str, *, quantity: str, reason: str) -> QuotaFile:
        """Hand room back to a quota when the consumption behind it was wrong.

        Lodging consumes quota, and the release that follows a void or an amendment is
        automatic. This is the other case: a consumption that the ledger still holds but
        that the file no longer supports - a declaration deleted outside the tool, a line
        moved to another heading, an opening balance that was entered too high. Without a
        way to give the room back the heading reads short for the rest of the period and a
        trader is refused a reduced rate they are entitled to.

        It is a correction, not a discount: it never hands back more than is in use, it
        refuses a closed quota, and it needs a reason that stays on the audit trail beside
        the quantity, because the next person to read the utilisation report will ask.
        """
        note = require_reason(
            reason,
            message="releasing quota needs a reason: it stays on the audit trail",
            **{"quota": quota_id},
        )
        amount = Quantity.parse(quantity)
        if amount.milli <= 0:
            raise DutyloomError(ErrorCode.INVALID_QUANTITY, "the quantity to release must be positive")
        quota = self.repos.quotas.get(quota_id)
        if quota.state is QuotaState.CLOSED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this quota is closed, so there is no room to hand back",
                details={"quota": quota_id},
            )
        if amount.milli > quota.used_quantity.milli:
            raise DutyloomError(
                ErrorCode.INVALID_QUANTITY,
                "the release is larger than the quantity in use",
                details={"used": quota.used_quantity.format(), "requested": amount.format()},
            )
        released = self.repos.quotas.release(quota.id, amount)
        self.repos.session.record(
            "quota",
            quota.id,
            "release",
            {"released": amount.format(), "used": released.used_quantity.format(), "reason": note},
        )
        return self.file_for(quota.id)

    def extend(self, quota_id: str, *, valid_to: str) -> QuotaFile:
        """Move a quota's last day forward when the authority extends it."""
        quota = self.repos.quotas.get(quota_id)
        if quota.state is QuotaState.CLOSED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this quota is closed; extending it would reopen a ceiling that was shut",
                details={"quota": quota_id},
            )
        period = require_period(quota.period.start.isoformat(), valid_to)
        require_extension(quota.period.end, period.end, field=quota_id, subject="quota")
        self.repos.quotas.set_period(quota_id, period)
        return self.file_for(quota_id)


__all__ = ["QuotaFile", "QuotaService"]
