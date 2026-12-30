"""Housekeeping sweeps.

Three things in this product go stale on their own: a bond past its validity, a
bonded movement past its deadline, and a quota whose period has ended. The sweep
brings the database back in line with the calendar and reports what it changed.
It is idempotent: running it twice changes nothing the second time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.spec.billing import Bond, TransitMovement
from dutyloom.spec.drawback import DrawbackClaim
from dutyloom.spec.enums import DrawbackState, QuotaState
from dutyloom.spec.programs import Quota
from dutyloom.store.quotas_repo import QuotaFilter

DRAWBACK_WARNING_DAYS = 14


@dataclass
class SweepReport:
    """What one sweep changed, and what needs a human soon."""

    expired_bonds: list[Bond] = field(default_factory=list)
    expired_transits: list[TransitMovement] = field(default_factory=list)
    closed_quotas: list[Quota] = field(default_factory=list)
    expiring_drawbacks: list[DrawbackClaim] = field(default_factory=list)

    @property
    def changed(self) -> int:
        return len(self.expired_bonds) + len(self.expired_transits) + len(self.closed_quotas)

    def to_dict(self) -> dict[str, object]:
        return {
            "expired_bonds": [bond.to_dict() for bond in self.expired_bonds],
            "expired_transits": [movement.to_dict() for movement in self.expired_transits],
            "closed_quotas": [quota.to_dict() for quota in self.closed_quotas],
            "expiring_drawbacks": [claim.to_dict() for claim in self.expiring_drawbacks],
            "changed": self.changed,
        }


class SweepService:
    """Runs the calendar-driven transitions."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def run(self, *, dry_run: bool = False) -> SweepReport:
        """Every calendar-driven change, or the same changes undone.

        A plan that skips the work cannot know what the work would find: the dry run used to
        leave out the expired bonds and transits entirely, so a broker who asked what the sweep
        would change was told nothing was due while the run expired three facilities. The plan
        is now the run inside a savepoint.
        """
        now = self.repos.session.clock.now()
        if not dry_run:
            return self._sweep(now)
        with self.repos.session.savepoint():
            return self._sweep(now)

    def _sweep(self, now: datetime) -> SweepReport:
        report = SweepReport()
        report.expired_bonds = self.repos.billing.expire_bonds(now)
        report.expired_transits = self.repos.billing.expire_transits(now)
        report.closed_quotas = self._close_finished_quotas(now)
        report.expiring_drawbacks = self._expiring_drawbacks(now)
        return report

    def _close_finished_quotas(self, now: datetime) -> list[Quota]:
        today = day_of(now, self.repos.session.timezone)
        closed: list[Quota] = []
        for quota in self.repos.quotas.all(QuotaFilter(limit=None)):
            if quota.state is not QuotaState.OPEN or not quota.period.is_before(today):
                continue
            closed.append(self.repos.quotas.close(quota.id))
        return closed

    def _expiring_drawbacks(self, now: datetime) -> list[DrawbackClaim]:
        horizon = now + timedelta(days=DRAWBACK_WARNING_DAYS)
        return [
            claim
            for claim in self.repos.drawback.all(DrawbackState.DRAFT, limit=None)
            if now <= claim.window_end <= horizon
        ]
