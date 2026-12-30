"""How much of each tariff quota has been used."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.spec.programs import Quota
from dutyloom.store.quotas_repo import QuotaFilter

EXHAUSTED = "exhausted"
CLOSING = "closing"
RUNNING = "running"
UNOPENED = "not open"

#: A quota this far used is worth a warning before it runs out under a declaration.
NEARLY_FULL_PERCENT = Decimal("80")


@dataclass(frozen=True)
class QuotaUsage:
    """One quota's consumption."""

    quota: Quota
    heading_code: str
    percent_used: Decimal
    days_left: int = 0

    @property
    def state(self) -> str:
        """What the quota is doing, in the terms a declarant needs.

        A quota is only worth watching while it can still be claimed, so a closed one reads as
        not open whatever its consumption. Between the two, exhausted is a fact and closing is
        a warning: the difference between "the rate is gone" and "the rate is going".
        """
        if not self.quota.is_open_on(self.quota.period.end):
            return UNOPENED
        if self.quota.remaining().milli == 0:
            return EXHAUSTED
        if self.percent_used >= NEARLY_FULL_PERCENT:
            return CLOSING
        return RUNNING

    def to_dict(self) -> dict[str, Any]:
        payload = self.quota.to_dict()
        payload["heading_code"] = self.heading_code
        payload["percent_used"] = f"{self.percent_used:.2f}"
        payload["days_left"] = self.days_left
        payload["state"] = self.state
        return payload


@dataclass(frozen=True)
class QuotaUtilizationReport:
    """Every quota in the window, most used first."""

    rows: tuple[QuotaUsage, ...]
    as_of: datetime | None = None
    # How many quotas the report read and how many of them it shows: the counts above are
    # totals over every quota, and a listing cut by --limit says so rather than reading as all.
    rows_total: int = 0

    @property
    def exhausted(self) -> int:
        return sum(1 for row in self.rows if row.state == EXHAUSTED)

    @property
    def closing(self) -> int:
        return sum(1 for row in self.rows if row.state == CLOSING)

    def to_dict(self) -> dict[str, Any]:
        total = max(self.rows_total, len(self.rows))
        return {
            "as_of": self.as_of.isoformat() if self.as_of else None,
            "quotas": len(self.rows),
            "rows_shown": len(self.rows),
            "rows_total": total,
            "exhausted": self.exhausted,
            "closing": self.closing,
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, limit: int | None = None, closing_only: bool = False) -> QuotaUtilizationReport:
    """Every quota, most used first, with the days left in its period.

    ``closing_only`` keeps the quotas that are exhausted or nearly so, which is the list
    somebody checks before quoting a reduced rate to a client: quoting a rate the quota can no
    longer honour is a promise the ledger will have to break at the desk.
    """
    now = repos.session.clock.now()
    today = day_of(now, repos.session.timezone)
    spec = QuotaFilter(limit=limit)
    quotas = repos.quotas.all(spec)
    # The count comes from the database, not from the page: a listing cut to two rows still has
    # to say how many quotas there are.
    total = repos.quotas.count(QuotaFilter())
    heading_ids = [quota.heading_id for quota in quotas]
    headings = repos.tariff.require_many(heading_ids) if heading_ids else {}
    rows = []
    for quota in quotas:
        limit_milli = quota.limit_quantity.milli
        percent = (
            Decimal(quota.used_quantity.milli) / Decimal(limit_milli) * 100 if limit_milli else Decimal(0)
        )
        heading_code = headings[quota.heading_id].code if quota.heading_id in headings else ""
        rows.append(
            QuotaUsage(
                quota=quota,
                heading_code=heading_code,
                percent_used=percent,
                days_left=max(0, (quota.period.end - today).days),
            )
        )
    rows.sort(key=lambda row: row.percent_used, reverse=True)
    if closing_only:
        rows = [row for row in rows if row.state in {EXHAUSTED, CLOSING}]
    return QuotaUtilizationReport(rows=tuple(rows), as_of=now, rows_total=total)


__all__ = [
    "CLOSING",
    "EXHAUSTED",
    "NEARLY_FULL_PERCENT",
    "RUNNING",
    "UNOPENED",
    "QuotaUsage",
    "QuotaUtilizationReport",
    "build",
]
